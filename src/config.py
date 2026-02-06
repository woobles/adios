from pydantic_settings import BaseSettings
from typing import Optional
from functools import lru_cache


class Settings(BaseSettings):
    # Application
    SECRET_KEY: str = "change-me-in-production"
    BASE_URL: str = "http://localhost:8000"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "postgresql://adios:password@localhost:5432/adios"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Gemini API
    GOOGLE_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.0-flash"

    # Processing
    AD_CONFIDENCE_THRESHOLD: float = 0.7
    CROSSFADE_MS: int = 50
    MAX_EPISODE_DURATION_HOURS: int = 6
    CHUNK_DURATION_MINUTES: int = 30

    # Storage
    STORAGE_PATH: str = "/var/adios/audio"

    # Polling
    DEFAULT_POLL_INTERVAL_MINUTES: int = 60

    model_config = {
        "env_file": ".env",
        "case_sensitive": True,
    }


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
