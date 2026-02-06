from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, ForeignKey, Enum
from sqlalchemy.orm import relationship
import enum

from .base import Base, TimestampMixin


class EpisodeStatus(str, enum.Enum):
    PENDING = "pending"
    DOWNLOADING = "downloading"
    ANALYZING = "analyzing"
    TRIMMING = "trimming"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"  # No ads detected


class Episode(Base, TimestampMixin):
    """A podcast episode from a feed."""

    __tablename__ = "episodes"

    id = Column(Integer, primary_key=True, index=True)
    feed_id = Column(
        Integer,
        ForeignKey("feeds.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    guid = Column(String(512), nullable=False, index=True)
    title = Column(String(512), nullable=False)
    description = Column(Text, nullable=True)
    original_audio_url = Column(Text, nullable=False)
    processed_audio_path = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    processed_duration_ms = Column(Integer, nullable=True)
    publish_date = Column(DateTime, nullable=True)
    status = Column(
        Enum(EpisodeStatus),
        default=EpisodeStatus.PENDING,
        index=True
    )
    error_message = Column(Text, nullable=True)
    transcript_json = Column(JSON, nullable=True)
    metadata_json = Column(JSON, nullable=True)

    feed = relationship("Feed", back_populates="episodes")
    ad_segments = relationship(
        "AdSegment",
        back_populates="episode",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Episode {self.id}: {self.title[:30]}>"
