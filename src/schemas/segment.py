from pydantic import BaseModel
from typing import Optional
from datetime import datetime

from ..models.ad_segment import AdType


class AdSegmentCreate(BaseModel):
    """Schema for creating a manual ad segment."""
    start_ms: int
    end_ms: int
    ad_type: AdType = AdType.UNKNOWN
    sponsor_name: Optional[str] = None


class AdSegmentUpdate(BaseModel):
    """Schema for updating an ad segment."""
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    ad_type: Optional[AdType] = None
    sponsor_name: Optional[str] = None


class AdSegmentResponse(BaseModel):
    """Schema for ad segment responses."""
    id: int
    episode_id: int
    start_ms: int
    end_ms: int
    duration_ms: int
    confidence: float
    ad_type: AdType
    transcript_text: Optional[str] = None
    sponsor_name: Optional[str] = None
    is_manual: bool
    created_at: datetime

    model_config = {"from_attributes": True}
