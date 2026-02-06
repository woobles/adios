import logging
from pathlib import Path
from typing import List, Tuple

from pydub import AudioSegment
from pydub.effects import normalize

from ..config import settings

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Handle audio trimming, concatenation, and export."""

    def __init__(self, crossfade_ms: int = None):
        self.crossfade_ms = crossfade_ms or settings.CROSSFADE_MS

    def remove_segments(
        self,
        audio_path: Path,
        segments_to_remove: List[dict],
        output_path: Path
    ) -> dict:
        """
        Remove ad segments from audio file.

        Args:
            audio_path: Path to original audio
            segments_to_remove: List of {start_ms, end_ms} dicts
            output_path: Where to save processed audio

        Returns:
            dict with processing stats
        """
        logger.info(f"Loading audio from {audio_path}")

        # Load audio
        audio = AudioSegment.from_file(str(audio_path))
        original_duration = len(audio)

        logger.info(f"Original duration: {original_duration}ms")

        if not segments_to_remove:
            # No segments to remove, just copy
            self._export(audio, output_path, audio_path)
            return {
                "original_duration_ms": original_duration,
                "processed_duration_ms": original_duration,
                "removed_duration_ms": 0,
                "segments_removed": 0,
            }

        # Sort segments by start time
        sorted_segments = sorted(segments_to_remove, key=lambda x: x["start_ms"])

        # Merge overlapping segments
        merged = self._merge_overlapping_segments(sorted_segments)
        logger.info(f"Processing {len(merged)} segments (merged from {len(sorted_segments)})")

        # Extract non-ad regions
        keep_regions = self._invert_segments(merged, original_duration)
        logger.info(f"Keeping {len(keep_regions)} regions")

        # Concatenate with crossfade
        result = self._concatenate_with_crossfade(audio, keep_regions)

        # Normalize audio levels
        result = normalize(result)

        # Export maintaining original format
        self._export(result, output_path, audio_path)

        removed_duration = original_duration - len(result)
        logger.info(f"Processed duration: {len(result)}ms, removed: {removed_duration}ms")

        return {
            "original_duration_ms": original_duration,
            "processed_duration_ms": len(result),
            "removed_duration_ms": removed_duration,
            "segments_removed": len(merged),
        }

    def _merge_overlapping_segments(
        self,
        segments: List[dict]
    ) -> List[dict]:
        """Merge segments that overlap or are adjacent."""
        if not segments:
            return []

        merged = [dict(segments[0])]  # Copy first segment

        for current in segments[1:]:
            last = merged[-1]

            # Check if current overlaps or is adjacent to last
            # Allow small gap (100ms) to merge nearly-touching segments
            if current["start_ms"] <= last["end_ms"] + 100:
                # Extend the end of the last segment
                last["end_ms"] = max(last["end_ms"], current["end_ms"])
            else:
                merged.append(dict(current))

        return merged

    def _invert_segments(
        self,
        remove_segments: List[dict],
        total_duration: int
    ) -> List[Tuple[int, int]]:
        """Convert segments-to-remove into segments-to-keep."""
        if not remove_segments:
            return [(0, total_duration)]

        keep_regions = []
        current_pos = 0

        for seg in remove_segments:
            start = seg["start_ms"]
            end = seg["end_ms"]

            # Keep region before this segment
            if current_pos < start:
                keep_regions.append((current_pos, start))

            current_pos = end

        # Keep region after last segment
        if current_pos < total_duration:
            keep_regions.append((current_pos, total_duration))

        return keep_regions

    def _concatenate_with_crossfade(
        self,
        audio: AudioSegment,
        keep_regions: List[Tuple[int, int]]
    ) -> AudioSegment:
        """Concatenate audio regions with smooth crossfades."""
        if not keep_regions:
            return AudioSegment.empty()

        # Start with first region
        first_start, first_end = keep_regions[0]
        result = audio[first_start:first_end]

        # Append remaining regions with crossfade
        for start, end in keep_regions[1:]:
            segment = audio[start:end]

            # Only crossfade if both segments are long enough
            if len(result) > self.crossfade_ms and len(segment) > self.crossfade_ms:
                result = result.append(segment, crossfade=self.crossfade_ms)
            else:
                result = result + segment

        return result

    def _export(
        self,
        audio: AudioSegment,
        output_path: Path,
        original_path: Path
    ) -> None:
        """Export audio in original format with appropriate settings."""
        ext = original_path.suffix.lower().lstrip(".")

        format_params = {
            "mp3": {"format": "mp3", "bitrate": "192k"},
            "m4a": {"format": "mp4", "codec": "aac"},
            "ogg": {"format": "ogg", "codec": "libvorbis"},
            "wav": {"format": "wav"},
        }

        params = format_params.get(ext, {"format": "mp3", "bitrate": "192k"})

        logger.info(f"Exporting to {output_path} with params: {params}")
        audio.export(str(output_path), **params)


class BoundaryRefiner:
    """
    Refine ad segment boundaries using audio analysis.

    LLM-detected timestamps may not align perfectly with natural audio
    boundaries (breaths, pauses). This class uses audio analysis to
    find optimal cut points.
    """

    def __init__(self, search_window_ms: int = 1500):
        self.search_window_ms = search_window_ms

    def refine_boundaries(
        self,
        audio_path: Path,
        segments: List[dict]
    ) -> List[dict]:
        """
        Refine all segment boundaries to natural audio cut points.

        Uses librosa for silence detection.
        """
        try:
            import librosa
            import numpy as np
        except ImportError:
            logger.warning("librosa not available, skipping boundary refinement")
            return segments

        logger.info(f"Refining boundaries for {len(segments)} segments")

        # Load audio for analysis
        y, sr = librosa.load(str(audio_path), sr=22050)

        refined = []
        for seg in segments:
            refined_start = self._find_optimal_cut(
                y, sr, seg["start_ms"], "start"
            )
            refined_end = self._find_optimal_cut(
                y, sr, seg["end_ms"], "end"
            )

            refined.append({
                **seg,
                "original_start_ms": seg["start_ms"],
                "original_end_ms": seg["end_ms"],
                "start_ms": refined_start,
                "end_ms": refined_end,
            })

        return refined

    def _find_optimal_cut(
        self,
        y,  # numpy array
        sr: int,
        timestamp_ms: int,
        boundary_type: str
    ) -> int:
        """
        Find the best cut point near the given timestamp.

        Looks for silence/low energy regions near the timestamp.
        """
        import numpy as np

        # Convert to samples
        center_sample = int((timestamp_ms / 1000) * sr)
        window_samples = int((self.search_window_ms / 1000) * sr)

        # Define search window
        start_sample = max(0, center_sample - window_samples)
        end_sample = min(len(y), center_sample + window_samples)

        if start_sample >= end_sample:
            return timestamp_ms

        # Extract window
        window = y[start_sample:end_sample]

        # Calculate RMS energy in small frames
        frame_length = int(0.01 * sr)  # 10ms frames
        hop_length = frame_length // 2

        # Compute RMS
        rms = []
        for i in range(0, len(window) - frame_length, hop_length):
            frame = window[i:i + frame_length]
            rms.append(np.sqrt(np.mean(frame ** 2)))

        rms = np.array(rms)

        if len(rms) == 0:
            return timestamp_ms

        # Find frames with low energy (potential silence)
        threshold = np.percentile(rms, 25)  # 25th percentile
        low_energy_frames = np.where(rms < threshold)[0]

        if len(low_energy_frames) == 0:
            return timestamp_ms

        # Find the low-energy frame closest to center
        center_frame = len(rms) // 2

        if boundary_type == "start":
            # For start boundary, prefer silence just before the timestamp
            candidates = low_energy_frames[low_energy_frames <= center_frame]
            if len(candidates) == 0:
                candidates = low_energy_frames
            best_frame = candidates[-1]  # Last one before center
        else:
            # For end boundary, prefer silence just after the timestamp
            candidates = low_energy_frames[low_energy_frames >= center_frame]
            if len(candidates) == 0:
                candidates = low_energy_frames
            best_frame = candidates[0]  # First one after center

        # Convert frame index back to timestamp
        sample_offset = best_frame * hop_length
        optimal_sample = start_sample + sample_offset
        optimal_ms = int((optimal_sample / sr) * 1000)

        logger.debug(
            f"Refined {boundary_type} boundary: {timestamp_ms}ms -> {optimal_ms}ms"
        )

        return optimal_ms
