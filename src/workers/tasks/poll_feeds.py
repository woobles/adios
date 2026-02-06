import logging
from datetime import datetime
from celery import shared_task
import feedparser
from email.utils import parsedate_to_datetime

from ...database import SessionLocal
from ...models import Feed, Episode, EpisodeStatus
from .process_episode import process_episode

logger = logging.getLogger(__name__)


@shared_task(bind=True)
def poll_all_feeds(self):
    """Poll all active feeds that are due for checking."""
    db = SessionLocal()
    try:
        feeds = db.query(Feed).filter(Feed.is_active == True).all()
        logger.info(f"Polling {len(feeds)} active feeds")

        for feed in feeds:
            poll_single_feed.delay(feed.id)

    finally:
        db.close()


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 60},
    retry_backoff=True
)
def poll_single_feed(self, feed_id: int):
    """
    Poll a single feed for new episodes.

    Steps:
    1. Fetch the original RSS feed
    2. Parse using feedparser
    3. Compare episode GUIDs with existing episodes
    4. Create Episode records for new ones
    5. Queue processing for new episodes
    """
    db = SessionLocal()
    try:
        feed = db.query(Feed).filter(Feed.id == feed_id).first()
        if not feed:
            logger.error(f"Feed {feed_id} not found")
            return

        logger.info(f"Polling feed: {feed.name}")

        # Parse the RSS feed
        parsed = feedparser.parse(feed.original_url)
        if parsed.bozo and not parsed.entries:
            logger.error(f"Failed to parse feed {feed.name}: {parsed.bozo_exception}")
            return

        # Get existing episode GUIDs
        existing_guids = set(
            guid for (guid,) in db.query(Episode.guid).filter(
                Episode.feed_id == feed_id
            ).all()
        )

        # Find new episodes
        new_episodes = []
        for entry in parsed.entries:
            guid = entry.get("id") or entry.get("link") or entry.get("title")
            if not guid or guid in existing_guids:
                continue

            # Get audio URL from enclosure
            audio_url = None
            for enclosure in entry.get("enclosures", []):
                if enclosure.get("type", "").startswith("audio/"):
                    audio_url = enclosure.get("href") or enclosure.get("url")
                    break

            # Try links if no enclosure
            if not audio_url:
                for link in entry.get("links", []):
                    if link.get("type", "").startswith("audio/"):
                        audio_url = link.get("href")
                        break

            if not audio_url:
                logger.debug(f"Skipping entry without audio: {entry.get('title')}")
                continue

            # Parse publish date
            publish_date = None
            if entry.get("published_parsed"):
                publish_date = datetime(*entry.published_parsed[:6])
            elif entry.get("published"):
                try:
                    publish_date = parsedate_to_datetime(entry.published)
                except Exception:
                    pass

            # Get duration if available
            duration_ms = None
            itunes_duration = entry.get("itunes_duration")
            if itunes_duration:
                duration_ms = parse_duration_to_ms(itunes_duration)

            episode = Episode(
                feed_id=feed_id,
                guid=guid,
                title=entry.get("title", "Untitled Episode"),
                description=entry.get("summary") or entry.get("description"),
                original_audio_url=audio_url,
                publish_date=publish_date,
                duration_ms=duration_ms,
                status=EpisodeStatus.PENDING,
                metadata_json={
                    "author": entry.get("author"),
                    "link": entry.get("link"),
                },
            )
            new_episodes.append(episode)

        if new_episodes:
            db.add_all(new_episodes)
            db.commit()
            logger.info(f"Added {len(new_episodes)} new episodes for {feed.name}")

            # Queue processing for each new episode
            for episode in new_episodes:
                db.refresh(episode)
                process_episode.delay(episode.id)

        # Update last polled timestamp
        feed.last_polled_at = datetime.utcnow()
        db.commit()

    except Exception as e:
        logger.exception(f"Error polling feed {feed_id}: {e}")
        raise
    finally:
        db.close()


def parse_duration_to_ms(duration_str: str) -> int:
    """Parse iTunes duration string to milliseconds."""
    try:
        parts = duration_str.split(":")
        if len(parts) == 3:
            hours, minutes, seconds = map(int, parts)
        elif len(parts) == 2:
            hours = 0
            minutes, seconds = map(int, parts)
        else:
            return int(duration_str) * 1000

        return (hours * 3600 + minutes * 60 + seconds) * 1000
    except (ValueError, TypeError):
        return 0
