from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from ..database import get_db
from ..models import Episode, AdSegment
from ..schemas.segment import AdSegmentCreate, AdSegmentUpdate, AdSegmentResponse

router = APIRouter()


def segment_to_response(segment: AdSegment) -> AdSegmentResponse:
    """Convert an AdSegment model to response."""
    return AdSegmentResponse(
        id=segment.id,
        episode_id=segment.episode_id,
        start_ms=segment.start_ms,
        end_ms=segment.end_ms,
        duration_ms=segment.duration_ms,
        confidence=segment.confidence,
        ad_type=segment.ad_type,
        transcript_text=segment.transcript_text,
        sponsor_name=segment.sponsor_name,
        is_manual=segment.is_manual,
        created_at=segment.created_at,
    )


@router.get("/episode/{episode_id}", response_model=List[AdSegmentResponse])
async def list_segments(
    episode_id: int,
    db: Session = Depends(get_db)
) -> List[AdSegmentResponse]:
    """List all detected ad segments for an episode."""
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    segments = db.query(AdSegment).filter(
        AdSegment.episode_id == episode_id
    ).order_by(AdSegment.start_ms).all()

    return [segment_to_response(s) for s in segments]


@router.post("/episode/{episode_id}", response_model=AdSegmentResponse, status_code=201)
async def create_segment(
    episode_id: int,
    segment_data: AdSegmentCreate,
    db: Session = Depends(get_db)
) -> AdSegmentResponse:
    """Manually add a new ad segment."""
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    if segment_data.start_ms >= segment_data.end_ms:
        raise HTTPException(
            status_code=400,
            detail="start_ms must be less than end_ms"
        )

    segment = AdSegment(
        episode_id=episode_id,
        start_ms=segment_data.start_ms,
        end_ms=segment_data.end_ms,
        ad_type=segment_data.ad_type,
        sponsor_name=segment_data.sponsor_name,
        confidence=1.0,  # Manual segments have full confidence
        is_manual=True,
    )
    db.add(segment)
    db.commit()
    db.refresh(segment)

    return segment_to_response(segment)


@router.patch("/{segment_id}", response_model=AdSegmentResponse)
async def update_segment(
    segment_id: int,
    segment_data: AdSegmentUpdate,
    db: Session = Depends(get_db)
) -> AdSegmentResponse:
    """Update segment boundaries or metadata."""
    segment = db.query(AdSegment).filter(AdSegment.id == segment_id).first()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    update_data = segment_data.model_dump(exclude_unset=True)

    # Validate timestamps if being updated
    start = update_data.get("start_ms", segment.start_ms)
    end = update_data.get("end_ms", segment.end_ms)
    if start >= end:
        raise HTTPException(
            status_code=400,
            detail="start_ms must be less than end_ms"
        )

    for field, value in update_data.items():
        setattr(segment, field, value)

    segment.is_manual = True  # Mark as manually edited
    db.commit()
    db.refresh(segment)

    return segment_to_response(segment)


@router.delete("/{segment_id}", status_code=204)
async def delete_segment(
    segment_id: int,
    db: Session = Depends(get_db)
) -> None:
    """Remove a segment (marks content as not an ad)."""
    segment = db.query(AdSegment).filter(AdSegment.id == segment_id).first()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    db.delete(segment)
    db.commit()


@router.post("/episode/{episode_id}/apply", status_code=202)
async def apply_segment_changes(
    episode_id: int,
    db: Session = Depends(get_db)
) -> dict:
    """
    Apply manual segment changes and regenerate processed audio.
    Returns task ID for tracking progress.
    """
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode:
        raise HTTPException(status_code=404, detail="Episode not found")

    # TODO: Trigger reprocessing task with updated segments

    return {
        "message": "Reprocessing queued",
        "episode_id": episode_id,
    }
