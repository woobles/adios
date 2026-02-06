import json
import logging
import re
from pathlib import Path
from typing import Optional

import google.generativeai as genai

from ..config import settings

logger = logging.getLogger(__name__)


class GeminiAudioAnalyzer:
    """
    Use Gemini's native audio understanding to:
    1. Transcribe with timestamps
    2. Identify ad segments in one call
    """

    PROMPT = """Analyze this podcast episode audio.

TASK 1: Transcribe the audio with timestamps for each segment (every 30 seconds or at natural breaks).

TASK 2: Identify ALL sponsored content, advertisements, and promotional segments.
For each ad segment, provide:
- start_time: The timestamp in seconds where the ad begins
- end_time: The timestamp in seconds where the ad ends
- ad_type: One of "host_read", "dynamic_insert", "sponsorship", or "promo"
- sponsor_name: The brand/company being advertised (if identifiable, otherwise null)
- confidence: Your confidence level from 0.0 to 1.0

Look for these common ad indicators:
- "This episode is brought to you by..."
- "This podcast is sponsored by..."
- "Use code [X] for..."
- "Go to [URL] to..."
- "Thanks to [SPONSOR] for supporting..."
- "Before we continue, a word from our sponsor..."
- Distinct changes in tone, pace, or audio quality
- Product descriptions with promotional language
- Discount codes or special offers

Be precise with timestamps - identify where the ad content actually starts and ends.
Include all ads even if they're from the same sponsor at different times.

Return your response as valid JSON with this exact structure:
{
  "transcript": [
    {"start": 0.0, "end": 30.0, "text": "..."},
    {"start": 30.0, "end": 60.0, "text": "..."}
  ],
  "ad_segments": [
    {
      "start_time": 120.5,
      "end_time": 180.0,
      "ad_type": "host_read",
      "sponsor_name": "Example Company",
      "confidence": 0.95,
      "transcript_text": "Brief description of what was said"
    }
  ]
}

If no ads are found, return an empty ad_segments array.
Only return the JSON, no other text."""

    def __init__(self, api_key: str, model: Optional[str] = None):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model or settings.GEMINI_MODEL)

    def analyze(self, audio_path: str) -> dict:
        """
        Upload audio and get transcription + ad detection.

        Args:
            audio_path: Path to the audio file

        Returns:
            dict with 'transcript' and 'ad_segments' keys
        """
        logger.info(f"Uploading audio file to Gemini: {audio_path}")

        # Upload the audio file
        audio_file = genai.upload_file(audio_path)

        logger.info("Analyzing audio with Gemini...")

        # Generate content with audio
        response = self.model.generate_content(
            [self.PROMPT, audio_file],
            generation_config=genai.GenerationConfig(
                temperature=0.1,  # Low temperature for more consistent output
                max_output_tokens=8192,
            ),
        )

        # Parse response
        result = self._parse_response(response.text)

        logger.info(
            f"Analysis complete: {len(result.get('transcript', []))} segments, "
            f"{len(result.get('ad_segments', []))} ads detected"
        )

        return result

    def _parse_response(self, response_text: str) -> dict:
        """Parse the JSON response from Gemini."""
        try:
            # Try to extract JSON from the response
            # Sometimes Gemini wraps it in markdown code blocks
            json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(1)
            else:
                # Try to find raw JSON
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                if json_match:
                    json_str = json_match.group(0)
                else:
                    json_str = response_text

            result = json.loads(json_str)

            # Validate structure
            if "transcript" not in result:
                result["transcript"] = []
            if "ad_segments" not in result:
                result["ad_segments"] = []

            # Validate ad segments
            valid_segments = []
            for seg in result["ad_segments"]:
                if "start_time" in seg and "end_time" in seg:
                    # Ensure numeric values
                    seg["start_time"] = float(seg["start_time"])
                    seg["end_time"] = float(seg["end_time"])
                    seg["confidence"] = float(seg.get("confidence", 0.8))

                    # Validate ad_type
                    valid_types = {"host_read", "dynamic_insert", "sponsorship", "promo", "unknown"}
                    if seg.get("ad_type") not in valid_types:
                        seg["ad_type"] = "unknown"

                    valid_segments.append(seg)

            result["ad_segments"] = valid_segments
            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Gemini response as JSON: {e}")
            logger.debug(f"Response text: {response_text[:500]}...")
            return {"transcript": [], "ad_segments": []}


class ChunkedGeminiAnalyzer(GeminiAudioAnalyzer):
    """
    Analyzer that handles long episodes by chunking.

    For episodes longer than 1 hour, splits into chunks with overlap
    and merges results.
    """

    CHUNK_DURATION_SECONDS = 1800  # 30 minutes
    OVERLAP_SECONDS = 60  # 1 minute overlap

    def analyze(self, audio_path: str) -> dict:
        """Analyze audio, chunking if necessary."""
        from pydub import AudioSegment

        audio = AudioSegment.from_file(audio_path)
        duration_seconds = len(audio) / 1000

        # If short enough, analyze directly
        if duration_seconds <= self.CHUNK_DURATION_SECONDS:
            return super().analyze(audio_path)

        logger.info(f"Audio is {duration_seconds}s, chunking for analysis")

        # Split into chunks
        chunks = self._split_audio(audio, audio_path)

        # Analyze each chunk
        all_transcripts = []
        all_ad_segments = []

        for chunk_info in chunks:
            chunk_path = chunk_info["path"]
            offset = chunk_info["offset_seconds"]

            logger.info(f"Analyzing chunk at offset {offset}s")
            result = super().analyze(str(chunk_path))

            # Adjust timestamps
            for seg in result.get("transcript", []):
                seg["start"] += offset
                seg["end"] += offset
                all_transcripts.append(seg)

            for seg in result.get("ad_segments", []):
                seg["start_time"] += offset
                seg["end_time"] += offset
                all_ad_segments.append(seg)

            # Clean up chunk file
            chunk_path.unlink(missing_ok=True)

        # Merge overlapping ad segments
        merged_ads = self._merge_overlapping_segments(all_ad_segments)

        return {
            "transcript": all_transcripts,
            "ad_segments": merged_ads,
        }

    def _split_audio(self, audio: "AudioSegment", original_path: str) -> list[dict]:
        """Split audio into overlapping chunks."""
        from pathlib import Path
        from ..services.storage_service import StorageService

        storage = StorageService()
        chunks = []

        duration_ms = len(audio)
        chunk_ms = self.CHUNK_DURATION_SECONDS * 1000
        overlap_ms = self.OVERLAP_SECONDS * 1000

        position = 0
        chunk_index = 0

        while position < duration_ms:
            end_position = min(position + chunk_ms, duration_ms)
            chunk = audio[position:end_position]

            # Save chunk to temp file
            chunk_path = storage.get_temp_path(f"chunk_{chunk_index}")
            # Use same extension as original
            ext = Path(original_path).suffix or ".mp3"
            chunk_path = chunk_path.with_suffix(ext)
            chunk.export(str(chunk_path), format=ext.lstrip("."))

            chunks.append({
                "path": chunk_path,
                "offset_seconds": position / 1000,
                "duration_seconds": len(chunk) / 1000,
            })

            # Move position, accounting for overlap
            position += chunk_ms - overlap_ms
            chunk_index += 1

        return chunks

    def _merge_overlapping_segments(self, segments: list[dict]) -> list[dict]:
        """Merge ad segments that overlap (from chunk boundaries)."""
        if not segments:
            return []

        # Sort by start time
        sorted_segments = sorted(segments, key=lambda x: x["start_time"])

        merged = [sorted_segments[0]]

        for current in sorted_segments[1:]:
            last = merged[-1]

            # Check if segments overlap or are very close
            gap = current["start_time"] - last["end_time"]
            if gap < self.OVERLAP_SECONDS:
                # Merge: extend the end time
                last["end_time"] = max(last["end_time"], current["end_time"])
                # Average confidence
                last["confidence"] = (last["confidence"] + current["confidence"]) / 2
            else:
                merged.append(current)

        return merged
