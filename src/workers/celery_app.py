from celery import Celery
from celery.schedules import crontab

from ..config import settings

celery_app = Celery(
    "adios",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "src.workers.tasks.poll_feeds",
        "src.workers.tasks.process_episode",
    ]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=2,
    result_expires=86400,  # 24 hours

    # Task routing
    task_routes={
        "src.workers.tasks.poll_feeds.*": {"queue": "polling"},
        "src.workers.tasks.process_episode.download_audio": {"queue": "downloads"},
        "src.workers.tasks.process_episode.analyze_audio": {"queue": "llm"},
        "src.workers.tasks.process_episode.trim_audio": {"queue": "processing"},
        "src.workers.tasks.process_episode.*": {"queue": "default"},
    },

    # Beat schedule for periodic tasks
    beat_schedule={
        "poll-active-feeds": {
            "task": "src.workers.tasks.poll_feeds.poll_all_feeds",
            "schedule": crontab(minute="*/15"),  # Every 15 minutes
        },
    }
)
