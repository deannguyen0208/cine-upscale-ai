"""
Video resolution and metadata detection using FFprobe.
"""
from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class VideoInfo:
    """Video metadata from FFprobe."""

    width: int
    height: int
    fps: float
    duration_sec: float
    total_frames: int
    codec_name: str
    path: Path

    @property
    def resolution_str(self) -> str:
        return f"{self.width}x{self.height}"

    @property
    def is_720p(self) -> bool:
        return self.height == 720

    @property
    def is_1080p(self) -> bool:
        return self.height == 1080

    @property
    def is_4k(self) -> bool:
        return self.width >= 3840 and self.height >= 2160


def _run_ffprobe(path: Path) -> Optional[dict]:
    """Run ffprobe -v quiet -print_format json and return parsed JSON."""
    path = Path(path).resolve()
    if not path.exists():
        logger.error("Video file not found: %s", path)
        return None
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        return json.loads(result.stdout)
    except subprocess.CalledProcessError as e:
        logger.error("ffprobe failed: %s", e.stderr)
        return None
    except FileNotFoundError:
        logger.error("ffprobe not found. Please install FFmpeg and add it to PATH.")
        return None
    except json.JSONDecodeError as e:
        logger.error("ffprobe output not valid JSON: %s", e)
        return None


def get_video_info(video_path: str | Path) -> Optional[VideoInfo]:
    """
    Detect video resolution and metadata using FFprobe.
    Returns VideoInfo or None if probe fails.
    """
    path = Path(video_path)
    data = _run_ffprobe(path)
    if not data:
        return None

    video_stream = None
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            video_stream = s
            break
    if not video_stream:
        logger.error("No video stream found")
        return None

    width = int(video_stream.get("width", 0))
    height = int(video_stream.get("height", 0))
    codec_name = video_stream.get("codec_name", "unknown")

    # FPS: can be r_frame_rate "30/1" or avg_frame_rate
    r_frame_rate = video_stream.get("r_frame_rate", "0/1")
    if "/" in str(r_frame_rate):
        num, den = map(int, r_frame_rate.split("/"))
        fps = num / den if den else 0.0
    else:
        fps = float(r_frame_rate)

    # Duration from format or stream
    duration_sec = 0.0
    for fmt in (data.get("format", {}), video_stream):
        if "duration" in fmt:
            try:
                duration_sec = float(fmt["duration"])
                break
            except (TypeError, ValueError):
                pass
    if duration_sec <= 0 and fps > 0:
        nb_frames = video_stream.get("nb_frames")
        if nb_frames:
            duration_sec = int(nb_frames) / fps

    total_frames = int(round(duration_sec * fps)) if fps > 0 else 0

    return VideoInfo(
        width=width,
        height=height,
        fps=fps,
        duration_sec=duration_sec,
        total_frames=total_frames,
        codec_name=codec_name,
        path=path,
    )
