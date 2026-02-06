import secrets
import string
from typing import Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import func
import feedparser

from ..models import Feed, Episode
from ..schemas.feed import FeedCreate, FeedUpdate
from ..config import settings


def generate_slug(length: int = 8) -> str:
    """Generate a random URL-safe slug."""
    alphabet = string.ascii_lowercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def parse_feed_metadata(url: str) -> dict:
    """Parse a podcast RSS feed and extract metadata."""
    parsed = feedparser.parse(url)
    feed_info = parsed.feed

    return {
        "title": getattr(feed_info, "title", "Unknown Podcast"),
        "description": getattr(feed_info, "description", ""),
        "author": getattr(feed_info, "author", ""),
        "image": getattr(feed_info, "image", {}).get("href", ""),
        "language": getattr(feed_info, "language", "en"),
        "link": getattr(feed_info, "link", ""),
    }


class FeedService:
    """Service for managing podcast feeds."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, feed_data: FeedCreate) -> Feed:
        """Create a new feed."""
        url = str(feed_data.url)

        # Check if feed already exists
        existing = self.db.query(Feed).filter(Feed.original_url == url).first()
        if existing:
            raise ValueError(f"Feed already exists with slug: {existing.rehosted_slug}")

        # Parse feed to get metadata
        metadata = parse_feed_metadata(url)
        name = feed_data.name or metadata.get("title", "Unknown Podcast")

        # Generate unique slug
        slug = generate_slug()
        while self.db.query(Feed).filter(Feed.rehosted_slug == slug).first():
            slug = generate_slug()

        feed = Feed(
            name=name,
            original_url=url,
            rehosted_slug=slug,
            poll_interval_minutes=feed_data.poll_interval_minutes,
            metadata_json=metadata,
        )
        self.db.add(feed)
        self.db.commit()
        self.db.refresh(feed)
        return feed

    def get(self, feed_id: int) -> Optional[Feed]:
        """Get a feed by ID."""
        return self.db.query(Feed).filter(Feed.id == feed_id).first()

    def get_by_slug(self, slug: str) -> Optional[Feed]:
        """Get a feed by its rehosted slug."""
        return self.db.query(Feed).filter(Feed.rehosted_slug == slug).first()

    def list(
        self,
        skip: int = 0,
        limit: int = 20,
        is_active: Optional[bool] = None
    ) -> tuple[list[Feed], int]:
        """List feeds with pagination."""
        query = self.db.query(Feed)

        if is_active is not None:
            query = query.filter(Feed.is_active == is_active)

        total = query.count()
        feeds = query.order_by(Feed.created_at.desc()).offset(skip).limit(limit).all()

        return feeds, total

    def update(self, feed_id: int, feed_data: FeedUpdate) -> Optional[Feed]:
        """Update a feed."""
        feed = self.get(feed_id)
        if not feed:
            return None

        update_data = feed_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(feed, field, value)

        self.db.commit()
        self.db.refresh(feed)
        return feed

    def delete(self, feed_id: int) -> bool:
        """Delete a feed and all its episodes."""
        feed = self.get(feed_id)
        if not feed:
            return False

        self.db.delete(feed)
        self.db.commit()
        return True

    def get_episode_count(self, feed_id: int) -> int:
        """Get the number of episodes for a feed."""
        return self.db.query(func.count(Episode.id)).filter(
            Episode.feed_id == feed_id
        ).scalar() or 0

    def get_feeds_due_for_polling(self) -> list[Feed]:
        """Get feeds that are due for polling."""
        now = datetime.utcnow()
        return self.db.query(Feed).filter(
            Feed.is_active == True,
            (Feed.last_polled_at == None) |
            (func.extract('epoch', now - Feed.last_polled_at) / 60 >= Feed.poll_interval_minutes)
        ).all()

    def mark_polled(self, feed_id: int) -> None:
        """Mark a feed as just polled."""
        feed = self.get(feed_id)
        if feed:
            feed.last_polled_at = datetime.utcnow()
            self.db.commit()
