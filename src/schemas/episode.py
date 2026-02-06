from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from ..models.episode import EpisodeStatus


class EpisodeResponse(BaseModel):
    """Schema for episode responses."""
    id: int
    feed_id: int
    guid: str
    title: str
    description: Optional[str] = None
    original_audio_url: str
    processed_audio_url: Optional[str] = None
    duration_ms: Optional[int] = None
    processed_duration_ms: Optional[int] = None
    publish_date: Optional[datetime] = None
    status: EpisodeStatus
    error_message: Optional[str] = None
    ad_segment_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EpisodeListResponse(BaseModel):
    """Schema for paginated episode list."""
    items: list[EpisodeResponse]
    total: int
    skip: int
    limit: int


class EpisodeProcessingStatus(BaseModel):
    """Detailed processing status for an episode."""
    id: int
    status: EpisodeStatus
    progress_message: str
    error_message: Optional[str] = None
    ad_segments_found: int = 0
    duration_removed_ms: int = 0
