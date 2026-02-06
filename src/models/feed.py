from sqlalchemy import Column, Integer, String, DateTime, Boolean, Text, JSON
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class Feed(Base, TimestampMixin):
    """A podcast feed to monitor and rehost."""

    __tablename__ = "feeds"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    original_url = Column(Text, nullable=False, unique=True)
    rehosted_slug = Column(String(64), nullable=False, unique=True, index=True)
    last_polled_at = Column(DateTime, nullable=True)
    poll_interval_minutes = Column(Integer, default=60)
    is_active = Column(Boolean, default=True, index=True)
    metadata_json = Column(JSON, nullable=True)

    episodes = relationship(
        "Episode",
        back_populates="feed",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Feed {self.id}: {self.name}>"
