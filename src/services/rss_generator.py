from feedgen.feed import FeedGenerator
from sqlalchemy.orm import Session
from typing import Optional

from ..models import Feed, Episode, EpisodeStatus
from ..config import settings


class RSSGeneratorService:
    """Generate rehosted podcast RSS feeds."""

    def __init__(self, db: Session, base_url: Optional[str] = None):
        self.db = db
        self.base_url = base_url or settings.BASE_URL

    def generate_feed(self, feed: Feed) -> str:
        """
        Generate RSS XML for a rehosted feed.

        Features:
        - Preserves original feed metadata
        - Updates enclosure URLs to point to processed audio
        - Updates durations for trimmed episodes
        - Falls back to original audio for unprocessed episodes
        """
        fg = FeedGenerator()
        fg.load_extension("podcast")

        # Set feed metadata from original
        self._set_feed_metadata(fg, feed)

        # Add episodes
        episodes = self._get_published_episodes(feed.id)
        for episode in episodes:
            self._add_episode_entry(fg, feed, episode)

        return fg.rss_str(pretty=True).decode("utf-8")

    def _set_feed_metadata(self, fg: FeedGenerator, feed: Feed) -> None:
        """Copy metadata from original feed."""
        meta = feed.metadata_json or {}

        fg.title(feed.name)
        fg.link(href=f"{self.base_url}/api/rss/{feed.rehosted_slug}", rel="self")
        fg.link(href=meta.get("link", self.base_url), rel="alternate")
        fg.description(meta.get("description", f"Ad-free version of {feed.name}"))
        fg.language(meta.get("language", "en"))
        fg.generator("Adios Podcast Ad Remover")

        # Podcast-specific metadata
        if meta.get("author"):
            fg.podcast.itunes_author(meta["author"])
        if meta.get("image"):
            fg.podcast.itunes_image(meta["image"])
            fg.image(url=meta["image"], title=feed.name)

    def _add_episode_entry(
        self,
        fg: FeedGenerator,
        feed: Feed,
        episode: Episode
    ) -> None:
        """Add an episode to the feed."""
        fe = fg.add_entry()
        fe.id(episode.guid)
        fe.title(episode.title)

        if episode.description:
            fe.description(episode.description)
            fe.content(episode.description, type="html")

        if episode.publish_date:
            fe.published(episode.publish_date)

        # Determine audio URL and duration
        if episode.status == EpisodeStatus.COMPLETED and episode.processed_audio_path:
            audio_url = f"{self.base_url}/api/rss/{feed.rehosted_slug}/audio/{episode.id}"
            duration_ms = episode.processed_duration_ms or episode.duration_ms
        else:
            # Fall back to original audio
            audio_url = episode.original_audio_url
            duration_ms = episode.duration_ms

        # Add enclosure (the audio file)
        fe.enclosure(
            url=audio_url,
            length="0",  # Would need actual file size
            type="audio/mpeg"
        )

        # Duration in HH:MM:SS format for iTunes
        if duration_ms:
            fe.podcast.itunes_duration(self._format_duration(duration_ms))

        # Add episode metadata
        meta = episode.metadata_json or {}
        if meta.get("author"):
            fe.author({"name": meta["author"]})

    def _format_duration(self, ms: int) -> str:
        """Convert milliseconds to HH:MM:SS format."""
        seconds = ms // 1000
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)

        if hours > 0:
            return f"{hours:d}:{minutes:02d}:{secs:02d}"
        else:
            return f"{minutes:d}:{secs:02d}"

    def _get_published_episodes(self, feed_id: int) -> list[Episode]:
        """Get episodes ready for the feed."""
        return (
            self.db.query(Episode)
            .filter(Episode.feed_id == feed_id)
            .filter(Episode.status.in_([
                EpisodeStatus.COMPLETED,
                EpisodeStatus.SKIPPED,
                EpisodeStatus.PENDING,  # Show with original audio while processing
            ]))
            .order_by(Episode.publish_date.desc())
            .limit(100)  # Most recent 100 episodes
            .all()
        )
