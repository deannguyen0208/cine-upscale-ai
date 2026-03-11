"""
Encode upscaled frames to final video using FFmpeg with NVENC H.265.
Falls back to libx265 if NVENC unavailable.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Output 4K resolution
OUTPUT_WIDTH = 3840
OUTPUT_HEIGHT = 2160


class Encoder:
    """Encode PNG frame sequence to MP4 (HEVC). Prefers NVENC, fallback to libx265."""

    def __init__(self, ffmpeg_cmd: str = "ffmpeg", prefer_nvenc: bool = True):
        self.ffmpeg_cmd = ffmpeg_cmd
        self.prefer_nvenc = prefer_nvenc
        self._nvenc_available: Optional[bool] = None

    def _check_nvenc(self) -> bool:
        """Detect if hevc_nvenc is available."""
        if self._nvenc_available is not None:
            return self._nvenc_available
        try:
            r = subprocess.run(
                [self.ffmpeg_cmd, "-encoders"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            self._nvenc_available = "hevc_nvenc" in (r.stdout or "")
            return self._nvenc_available
        except Exception:
            self._nvenc_available = False
            return False

    def encode(
        self,
        frames_dir: Path,
        output_path: Path,
        fps: float,
        pattern: str = "frame_%06d.png",
        width: int = OUTPUT_WIDTH,
        height: int = OUTPUT_HEIGHT,
    ) -> bool:
        """
        Encode frame sequence to output_path (MP4 HEVC).
        Uses hevc_nvenc if available, else libx265.
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        input_pattern = str(frames_dir / pattern)

        if self.prefer_nvenc and self._check_nvenc():
            return self._encode_nvenc(input_pattern, output_path, fps, width, height)
        return self._encode_cpu(input_pattern, output_path, fps, width, height)

    def _encode_nvenc(
        self,
        input_pattern: str,
        output_path: Path,
        fps: float,
        width: int,
        height: int,
    ) -> bool:
        """Encode with hevc_nvenc (H.265)."""
        cmd = [
            self.ffmpeg_cmd,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            input_pattern,
            "-c:v",
            "hevc_nvenc",
            "-preset",
            "p4",
            "-b:v",
            "15M",
            "-maxrate",
            "20M",
            "-bufsize",
            "30M",
            "-pix_fmt",
            "yuv420p",
            "-s",
            f"{width}x{height}",
            str(output_path),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=7200)
            logger.info("Encoded with NVENC: %s", output_path)
            return True
        except subprocess.CalledProcessError as e:
            logger.error("NVENC encode failed: %s", e.stderr)
            return False
        except FileNotFoundError:
            logger.error("FFmpeg not found.")
            return False

    def _encode_cpu(
        self,
        input_pattern: str,
        output_path: Path,
        fps: float,
        width: int,
        height: int,
    ) -> bool:
        """Encode with libx265 (CPU)."""
        cmd = [
            self.ffmpeg_cmd,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            input_pattern,
            "-c:v",
            "libx265",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-s",
            f"{width}x{height}",
            str(output_path),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=7200)
            logger.info("Encoded with libx265: %s", output_path)
            return True
        except subprocess.CalledProcessError as e:
            logger.error("libx265 encode failed: %s", e.stderr)
            return False
        except FileNotFoundError:
            return False
