import os
import shutil
from pathlib import Path
from typing import Optional, BinaryIO
import hashlib

from ..config import settings


class StorageService:
    """Handle audio file storage."""

    def __init__(self, base_path: Optional[str] = None):
        self.base_path = Path(base_path or settings.STORAGE_PATH)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def get_episode_dir(self, feed_slug: str, episode_id: int) -> Path:
        """Get the directory for storing an episode's files."""
        episode_dir = self.base_path / feed_slug / str(episode_id)
        episode_dir.mkdir(parents=True, exist_ok=True)
        return episode_dir

    def save_original(
        self,
        feed_slug: str,
        episode_id: int,
        content: bytes,
        extension: str = "mp3"
    ) -> Path:
        """Save the original downloaded audio file."""
        episode_dir = self.get_episode_dir(feed_slug, episode_id)
        file_path = episode_dir / f"original.{extension}"
        file_path.write_bytes(content)
        return file_path

    def save_processed(
        self,
        feed_slug: str,
        episode_id: int,
        content: bytes,
        extension: str = "mp3"
    ) -> Path:
        """Save the processed (ad-free) audio file."""
        episode_dir = self.get_episode_dir(feed_slug, episode_id)
        file_path = episode_dir / f"processed.{extension}"
        file_path.write_bytes(content)
        return file_path

    def get_processed_path(self, feed_slug: str, episode_id: int) -> Optional[Path]:
        """Get the path to a processed audio file if it exists."""
        episode_dir = self.get_episode_dir(feed_slug, episode_id)

        # Check for common audio extensions
        for ext in ["mp3", "m4a", "ogg", "wav"]:
            file_path = episode_dir / f"processed.{ext}"
            if file_path.exists():
                return file_path

        return None

    def get_original_path(self, feed_slug: str, episode_id: int) -> Optional[Path]:
        """Get the path to the original audio file if it exists."""
        episode_dir = self.get_episode_dir(feed_slug, episode_id)

        for ext in ["mp3", "m4a", "ogg", "wav"]:
            file_path = episode_dir / f"original.{ext}"
            if file_path.exists():
                return file_path

        return None

    def delete_episode_files(self, feed_slug: str, episode_id: int) -> bool:
        """Delete all files for an episode."""
        episode_dir = self.base_path / feed_slug / str(episode_id)
        if episode_dir.exists():
            shutil.rmtree(episode_dir)
            return True
        return False

    def delete_feed_files(self, feed_slug: str) -> bool:
        """Delete all files for a feed."""
        feed_dir = self.base_path / feed_slug
        if feed_dir.exists():
            shutil.rmtree(feed_dir)
            return True
        return False

    def get_temp_path(self, prefix: str = "adios") -> Path:
        """Get a temporary file path for processing."""
        temp_dir = self.base_path / "temp"
        temp_dir.mkdir(exist_ok=True)

        # Generate unique filename
        import uuid
        filename = f"{prefix}_{uuid.uuid4().hex}"
        return temp_dir / filename

    def cleanup_temp(self) -> int:
        """Clean up old temporary files. Returns count of files removed."""
        temp_dir = self.base_path / "temp"
        if not temp_dir.exists():
            return 0

        import time
        count = 0
        now = time.time()
        max_age = 3600 * 24  # 24 hours

        for file_path in temp_dir.iterdir():
            if file_path.is_file():
                age = now - file_path.stat().st_mtime
                if age > max_age:
                    file_path.unlink()
                    count += 1

        return count
