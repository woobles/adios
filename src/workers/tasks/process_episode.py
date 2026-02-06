import logging
from pathlib import Path
from celery import shared_task, chain
import httpx

from ...database import SessionLocal
from ...models import Episode, EpisodeStatus, AdSegment, AdType
from ...services.storage_service import StorageService
from ...processing.gemini_analyzer import GeminiAudioAnalyzer
from ...processing.audio_processor import AudioProcessor, BoundaryRefiner
from ...config import settings

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def process_episode(self, episode_id: int):
    """
    Main entry point for processing an episode.
    Runs the full pipeline: download -> analyze -> trim
    """
    db = SessionLocal()
    try:
        episode = db.query(Episode).filter(Episode.id == episode_id).first()
        if not episode:
            logger.error(f"Episode {episode_id} not found")
            return

        logger.info(f"Starting processing for episode: {episode.title}")

        # Run pipeline steps
        try:
            # Step 1: Download
            audio_path = download_audio_sync(episode, db)

            # Step 2: Analyze with Gemini
            ad_segments = analyze_audio_sync(episode, audio_path, db)

            # Step 3: Trim audio (if ads found)
            if ad_segments:
                trim_audio_sync(episode, audio_path, ad_segments, db)
            else:
                # No ads found - mark as skipped
                episode.status = EpisodeStatus.SKIPPED
                db.commit()
                logger.info(f"No ads found in episode: {episode.title}")

        except Exception as e:
            logger.exception(f"Error processing episode {episode_id}: {e}")
            episode.status = EpisodeStatus.FAILED
            episode.error_message = str(e)
            db.commit()
            raise

    finally:
        db.close()


def download_audio_sync(episode: Episode, db) -> Path:
    """Download the audio file for an episode."""
    logger.info(f"Downloading audio for episode {episode.id}")

    episode.status = EpisodeStatus.DOWNLOADING
    db.commit()

    storage = StorageService()

    # Determine file extension from URL
    url = episode.original_audio_url
    extension = "mp3"
    if ".m4a" in url:
        extension = "m4a"
    elif ".ogg" in url:
        extension = "ogg"
    elif ".wav" in url:
        extension = "wav"

    # Download the file
    with httpx.Client(timeout=600.0, follow_redirects=True) as client:
        response = client.get(url)
        response.raise_for_status()
        content = response.content

    # Save to storage
    audio_path = storage.save_original(
        episode.feed.rehosted_slug,
        episode.id,
        content,
        extension
    )

    logger.info(f"Downloaded {len(content)} bytes to {audio_path}")
    return audio_path


def analyze_audio_sync(episode: Episode, audio_path: Path, db) -> list[dict]:
    """Analyze audio with Gemini to detect ads."""
    logger.info(f"Analyzing audio for episode {episode.id}")

    episode.status = EpisodeStatus.ANALYZING
    db.commit()

    if not settings.GOOGLE_API_KEY:
        raise ValueError("GOOGLE_API_KEY not configured")

    analyzer = GeminiAudioAnalyzer(settings.GOOGLE_API_KEY)
    result = analyzer.analyze(str(audio_path))

    # Store transcript
    episode.transcript_json = result.get("transcript", [])

    # Store ad segments
    ad_segments = result.get("ad_segments", [])
    for seg in ad_segments:
        # Only store segments above confidence threshold
        if seg.get("confidence", 0) >= settings.AD_CONFIDENCE_THRESHOLD:
            ad_segment = AdSegment(
                episode_id=episode.id,
                start_ms=int(seg["start_time"] * 1000),
                end_ms=int(seg["end_time"] * 1000),
                confidence=seg.get("confidence", 0.8),
                ad_type=AdType(seg.get("ad_type", "unknown")),
                sponsor_name=seg.get("sponsor_name"),
                transcript_text=seg.get("transcript_text"),
                is_manual=False,
            )
            db.add(ad_segment)

    db.commit()
    logger.info(f"Found {len(ad_segments)} potential ad segments")

    # Return segments that passed threshold
    return [
        seg for seg in ad_segments
        if seg.get("confidence", 0) >= settings.AD_CONFIDENCE_THRESHOLD
    ]


def trim_audio_sync(
    episode: Episode,
    audio_path: Path,
    ad_segments: list[dict],
    db
) -> None:
    """Remove ad segments from the audio file."""
    logger.info(f"Trimming audio for episode {episode.id}")

    episode.status = EpisodeStatus.TRIMMING
    db.commit()

    storage = StorageService()
    processor = AudioProcessor()

    # Convert segments to format expected by processor
    segments_to_remove = [
        {
            "start_ms": int(seg["start_time"] * 1000),
            "end_ms": int(seg["end_time"] * 1000),
        }
        for seg in ad_segments
    ]

    # Refine boundaries to find clean cut points
    try:
        refiner = BoundaryRefiner()
        segments_to_remove = refiner.refine_boundaries(audio_path, segments_to_remove)
        logger.info("Refined segment boundaries using audio analysis")
    except Exception as e:
        logger.warning(f"Boundary refinement failed, using original timestamps: {e}")

    # Determine output path
    extension = audio_path.suffix.lstrip(".")
    output_path = storage.get_temp_path(f"processed_{episode.id}")
    output_path = output_path.with_suffix(f".{extension}")

    # Process audio
    result = processor.remove_segments(
        audio_path,
        segments_to_remove,
        output_path
    )

    # Save processed file to permanent storage
    processed_content = output_path.read_bytes()
    final_path = storage.save_processed(
        episode.feed.rehosted_slug,
        episode.id,
        processed_content,
        extension
    )

    # Clean up temp file
    output_path.unlink(missing_ok=True)

    # Update episode record
    episode.processed_audio_path = str(final_path)
    episode.processed_duration_ms = result["processed_duration_ms"]
    episode.status = EpisodeStatus.COMPLETED
    db.commit()

    logger.info(
        f"Processed episode {episode.id}: "
        f"removed {result['removed_duration_ms']}ms from {result['segments_removed']} segments"
    )
