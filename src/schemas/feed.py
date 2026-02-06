from pydantic import BaseModel, HttpUrl
from typing import Optional
from datetime import datetime


class FeedCreate(BaseModel):
    """Schema for creating a new feed."""
    url: HttpUrl
    name: Optional[str] = None
    poll_interval_minutes: int = 60


class FeedUpdate(BaseModel):
    """Schema for updating a feed."""
    name: Optional[str] = None
    poll_interval_minutes: Optional[int] = None
    is_active: Optional[bool] = None


class FeedResponse(BaseModel):
    """Schema for feed responses."""
    id: int
    name: str
    original_url: str
    rehosted_slug: str
    rehosted_url: str
    last_polled_at: Optional[datetime] = None
    poll_interval_minutes: int
    is_active: bool
    episode_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FeedListResponse(BaseModel):
    """Schema for paginated feed list."""
    items: list[FeedResponse]
    total: int
    skip: int
    limit: int
