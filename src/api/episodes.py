from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional

from ..database import get_db
from ..config import settings
from ..models import Episode, EpisodeStatus, AdSegment
from ..schemas.episode import EpisodeResponse, EpisodeListResponse, EpisodeProcessingStatus

router = APIRouter()


def episode_to_response(episode: Episode, db: Session) -> EpisodeResponse:
    """Convert an Episode model to an EpisodeResponse."""
    ad_count = db.query(func.count(AdSegment.id)).filter(
        AdSegment.episode_id == episode.id
    ).scalar() or 0

    processed_url = None
    if episode.status == EpisodeStatus.COMPLETED and episode.processed_audio_path:
        processed_url = f"{settings.BASE_URL}/api/rss/{episode.feed.rehosted_slug}/audio/{episode.id}"

    return EpisodeResponse(
        id=episode.id,
        feed_id=episode.feed_id,
        guid=episode.guid,
        title=episode.title,
        description=episode.description,
        original_audio_url=episode.original_audio_url,
        processed_audio_url=processed_url,
        duration_ms=episode.duration_ms,
        processed_duration_ms=episode.processed_duration_ms,
        publish_date=episode.publish_date,
        status=episode.status,
        error_message=episode.error_message,
        ad_segment_count=ad_count,
        created_at=episode.created_at,
        updated_at=episode.updated_at,
    )


@router.get("/", response_model=EpisodeListResponse)
async def list_episodes(
    feed_id: Optional[int] = None,
    status: Optional[EpisodeStatus] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
) -> EpisodeListResponse:
    """List episodes with optional filtering by feed or status."""
    query = db.query(Episode)

    if feed_id is not None:
        query = query.filter(Episode.feed_id == feed_id)
    if status is not None:
        query = query.filter(Episode.status == status)

    total = query.count()
    episodes = query.order_by(Episode.publish_date.desc()).offset(skip).limit(limit).all()

    return EpisodeListResponse(
        items=[episode_to_response(e, db) for e in episodes],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{episode_id}", response_model=EpisodeResponse)
async def get_episode(
    episode_id: int,
    db: Session = Depends(get_db)
) -> EpisodeResponse:
    """Get episode details including detected ad segments."""
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")
    return episode_to_response(episode, db)


@router.get("/{episode_id}/status", response_model=EpisodeProcessingStatus)
async def get_episode_status(
    episode_id: int,
    db: Session = Depends(get_db)
) -> EpisodeProcessingStatus:
    """Get detailed processing status for an episode."""
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    ad_count = db.query(func.count(AdSegment.id)).filter(
        AdSegment.episode_id == episode.id
    ).scalar() or 0

    duration_removed = 0
    if episode.duration_ms and episode.processed_duration_ms:
        duration_removed = episode.duration_ms - episode.processed_duration_ms

    status_messages = {
        EpisodeStatus.PENDING: "Waiting to be processed",
        EpisodeStatus.DOWNLOADING: "Downloading audio file",
        EpisodeStatus.ANALYZING: "Analyzing audio for ads with Gemini",
        EpisodeStatus.TRIMMING: "Removing detected ad segments",
        EpisodeStatus.COMPLETED: "Processing complete",
        EpisodeStatus.FAILED: "Processing failed",
        EpisodeStatus.SKIPPED: "No ads detected - using original audio",
    }

    return EpisodeProcessingStatus(
        id=episode.id,
        status=episode.status,
        progress_message=status_messages.get(episode.status, "Unknown"),
        error_message=episode.error_message,
        ad_segments_found=ad_count,
        duration_removed_ms=duration_removed,
    )


@router.post("/{episode_id}/reprocess", response_model=EpisodeResponse)
async def reprocess_episode(
    episode_id: int,
    db: Session = Depends(get_db)
) -> EpisodeResponse:
    """
    Reprocess an episode.

    Use cases:
    - After manual segment corrections
    - After a failed processing attempt
    """
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    # Reset status to pending
    episode.status = EpisodeStatus.PENDING
    episode.error_message = None
    db.commit()
    db.refresh(episode)

    # TODO: Trigger reprocessing task

    return episode_to_response(episode, db)


@router.get("/{episode_id}/transcript")
async def get_transcript(
    episode_id: int,
    db: Session = Depends(get_db)
) -> dict:
    """Get the full transcript with timestamps."""
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    if not episode.transcript_json:
        raise HTTPException(status_code=404, detail="Transcript not available")

    return {
        "episode_id": episode.id,
        "title": episode.title,
        "transcript": episode.transcript_json,
    }
