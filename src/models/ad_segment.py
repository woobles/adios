from sqlalchemy import Column, Integer, Float, String, Text, Boolean, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum

from .base import Base, TimestampMixin


class AdType(str, enum.Enum):
    HOST_READ = "host_read"
    DYNAMIC_INSERT = "dynamic_insert"
    SPONSORSHIP = "sponsorship"
    PROMO = "promo"
    UNKNOWN = "unknown"


class AdSegment(Base, TimestampMixin):
    """A detected advertisement segment within an episode."""

    __tablename__ = "ad_segments"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(
        Integer,
        ForeignKey("episodes.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    start_ms = Column(Integer, nullable=False)
    end_ms = Column(Integer, nullable=False)
    confidence = Column(Float, nullable=False, default=0.0)
    ad_type = Column(Enum(AdType), default=AdType.UNKNOWN)
    transcript_text = Column(Text, nullable=True)
    sponsor_name = Column(String(255), nullable=True)
    is_manual = Column(Boolean, default=False)

    episode = relationship("Episode", back_populates="ad_segments")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    def __repr__(self) -> str:
        return f"<AdSegment {self.id}: {self.start_ms}-{self.end_ms}ms>"
