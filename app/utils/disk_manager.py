"""
Temporary frame directory management and cleanup.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class DiskManager:
    """Create and clean temporary frame directories."""

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        self._temp_dir: Optional[Path] = None

    def create_temp_frames_dir(self, prefix: str = "cine_upscale_") -> Path:
        """Create a unique temporary directory for frames. Returns the path."""
        import tempfile

        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._temp_dir = Path(tempfile.mkdtemp(prefix=prefix, dir=str(self.base_dir)))
        logger.info("Created temp frames dir: %s", self._temp_dir)
        return self._temp_dir

    def get_temp_dir(self) -> Optional[Path]:
        """Return current temp dir if created."""
        return self._temp_dir

    def clean_temp_frames(self) -> bool:
        """Remove the temporary frames directory and all contents. Returns True on success."""
        if self._temp_dir is None:
            return True
        try:
            if self._temp_dir.exists():
                shutil.rmtree(self._temp_dir, ignore_errors=False)
                logger.info("Cleaned temp frames dir: %s", self._temp_dir)
            self._temp_dir = None
            return True
        except OSError as e:
            logger.warning("Failed to clean temp dir %s: %s", self._temp_dir, e)
            return False

    def ensure_dir(self, path: Path) -> Path:
        """Ensure directory exists; create if needed."""
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def free_space_gb(path: Path) -> float:
        """Return free space in GB for the drive containing path."""
        try:
            stat = shutil.disk_usage(path)
            return round(stat.free / (1024**3), 2)
        except OSError:
            return 0.0
