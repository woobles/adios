from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from ..database import get_db
from ..config import settings
from ..schemas.feed import FeedCreate, FeedUpdate, FeedResponse, FeedListResponse
from ..services.feed_service import FeedService
from ..workers.tasks.poll_feeds import poll_single_feed

router = APIRouter()


def feed_to_response(feed, service: FeedService) -> FeedResponse:
    """Convert a Feed model to a FeedResponse."""
    return FeedResponse(
        id=feed.id,
        name=feed.name,
        original_url=feed.original_url,
        rehosted_slug=feed.rehosted_slug,
        rehosted_url=f"{settings.BASE_URL}/api/rss/{feed.rehosted_slug}",
        last_polled_at=feed.last_polled_at,
        poll_interval_minutes=feed.poll_interval_minutes,
        is_active=feed.is_active,
        episode_count=service.get_episode_count(feed.id),
        created_at=feed.created_at,
        updated_at=feed.updated_at,
    )


@router.post("/", response_model=FeedResponse, status_code=201)
async def create_feed(
    feed_data: FeedCreate,
    db: Session = Depends(get_db)
) -> FeedResponse:
    """
    Add a new podcast feed for processing.

    - Validates the RSS feed URL
    - Parses initial feed metadata
    - Creates unique rehosted slug
    - Returns the rehosted feed URL
    """
    service = FeedService(db)
    try:
        feed = service.create(feed_data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse feed: {e}")

    # Trigger initial feed poll to discover episodes
    poll_single_feed.delay(feed.id)

    return feed_to_response(feed, service)


@router.get("/", response_model=FeedListResponse)
async def list_feeds(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
) -> FeedListResponse:
    """List all podcast feeds with pagination."""
    service = FeedService(db)
    feeds, total = service.list(skip=skip, limit=limit, is_active=is_active)

    return FeedListResponse(
        items=[feed_to_response(f, service) for f in feeds],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{feed_id}", response_model=FeedResponse)
async def get_feed(
    feed_id: int,
    db: Session = Depends(get_db)
) -> FeedResponse:
    """Get details for a specific feed."""
    service = FeedService(db)
    feed = service.get(feed_id)
    if not feed:
        raise HTTPException(status_code=404, detail="Feed not found")
    return feed_to_response(feed, service)


@router.patch("/{feed_id}", response_model=FeedResponse)
async def update_feed(
    feed_id: int,
    feed_data: FeedUpdate,
    db: Session = Depends(get_db)
) -> FeedResponse:
    """Update feed settings (poll interval, active status, etc.)."""
    service = FeedService(db)
    feed = service.update(feed_id, feed_data)
    if not feed:
        raise HTTPException(status_code=404, detail="Feed not found")
    return feed_to_response(feed, service)


@router.delete("/{feed_id}", status_code=204)
async def delete_feed(
    feed_id: int,
    db: Session = Depends(get_db)
) -> None:
    """Remove a feed and all its processed episodes."""
    service = FeedService(db)
    if not service.delete(feed_id):
        raise HTTPException(status_code=404, detail="Feed not found")


@router.post("/{feed_id}/refresh", response_model=FeedResponse)
async def refresh_feed(
    feed_id: int,
    db: Session = Depends(get_db)
) -> FeedResponse:
    """Manually trigger a feed poll to discover new episodes."""
    service = FeedService(db)
    feed = service.get(feed_id)
    if not feed:
        raise HTTPException(status_code=404, detail="Feed not found")

    # Trigger async feed poll task
    poll_single_feed.delay(feed.id)

    return feed_to_response(feed, service)
