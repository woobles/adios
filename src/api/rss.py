from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse, FileResponse
from sqlalchemy.orm import Session
from pathlib import Path

from ..database import get_db
from ..models import Feed, Episode, EpisodeStatus
from ..services.rss_generator import RSSGeneratorService
from ..services.storage_service import StorageService

router = APIRouter()


@router.get("/{slug}")
async def get_rehosted_feed(
    slug: str,
    db: Session = Depends(get_db)
) -> Response:
    """
    Serve the rehosted RSS feed with processed episodes.

    This is the URL users add to their podcast app.
    Returns valid podcast RSS/XML with:
    - Original feed metadata
    - Updated enclosure URLs pointing to processed audio
    - Updated durations reflecting trimmed content
    """
    feed = db.query(Feed).filter(Feed.rehosted_slug == slug).first()
    if not feed:
        raise HTTPException(status_code=404, detail="Feed not found")

    generator = RSSGeneratorService(db)
    rss_content = generator.generate_feed(feed)

    return Response(
        content=rss_content,
        media_type="application/rss+xml; charset=utf-8",
        headers={
            "Cache-Control": "public, max-age=300",  # Cache for 5 minutes
        }
    )


@router.get("/{slug}/audio/{episode_id}")
async def get_processed_audio(
    slug: str,
    episode_id: int,
    db: Session = Depends(get_db)
) -> FileResponse:
    """
    Serve processed audio file for an episode.

    Falls back to original audio if processing incomplete.
    """
    # Verify feed exists
    feed = db.query(Feed).filter(Feed.rehosted_slug == slug).first()
    if not feed:
        raise HTTPException(status_code=404, detail="Feed not found")

    # Get episode
    episode = db.query(Episode).filter(
        Episode.id == episode_id,
        Episode.feed_id == feed.id
    ).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    storage = StorageService()

    # Try to serve processed audio
    if episode.status == EpisodeStatus.COMPLETED:
        processed_path = storage.get_processed_path(slug, episode_id)
        if processed_path and processed_path.exists():
            return FileResponse(
                path=processed_path,
                media_type="audio/mpeg",
                filename=f"{episode_id}_processed.mp3",
            )

    # Fall back to original if we have it locally
    original_path = storage.get_original_path(slug, episode_id)
    if original_path and original_path.exists():
        return FileResponse(
            path=original_path,
            media_type="audio/mpeg",
            filename=f"{episode_id}_original.mp3",
        )

    # If we don't have the audio locally, redirect to original URL
    # This allows the feed to work while episodes are still processing
    from fastapi.responses import RedirectResponse
    return RedirectResponse(
        url=episode.original_audio_url,
        status_code=302
    )
