"""
Extract video frames to PNG using FFmpeg.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class FrameExtractor:
    """Extract frames from video to a directory as PNGs."""

    def __init__(self, ffmpeg_cmd: str = "ffmpeg"):
        self.ffmpeg_cmd = ffmpeg_cmd

    def extract(
        self,
        video_path: Path | str,
        output_dir: Path | str,
        pattern: str = "frame_%06d.png",
        overwrite: bool = True,
    ) -> Optional[Path]:
        """
        Extract all frames to output_dir as frame_000001.png, frame_000002.png, ...
        Returns output_dir on success, None on failure.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        out_pattern = output_dir / pattern

        cmd = [
            self.ffmpeg_cmd,
            "-i",
            str(video_path),
            "-vf",
            "format=rgb24",
            "-q:v",
            "1",
            "-y" if overwrite else "-n",
            str(out_pattern),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=3600)
            logger.info("Extracted frames to %s", output_dir)
            return output_dir
        except subprocess.CalledProcessError as e:
            logger.error("FFmpeg extract failed: %s", e.stderr)
            return None
        except FileNotFoundError:
            logger.error("FFmpeg not found. Please install FFmpeg and add it to PATH.")
            return None

    @staticmethod
    def count_frames(frames_dir: Path) -> int:
        """Count PNG files in directory (assumed naming frame_XXXXXX.png)."""
        if not frames_dir.is_dir():
            return 0
        return sum(1 for f in frames_dir.glob("frame_*.png"))
