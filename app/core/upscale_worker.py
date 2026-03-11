"""
Background worker for the full upscale pipeline (extract -> upscale -> encode).
Runs in QThread so the UI never freezes. Emits progress and ETA.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal

from app.core.frame_extractor import FrameExtractor
from app.core.upscale_engine import UpscaleEngine
from app.core.encoder import Encoder
from app.core.video_info import VideoInfo, get_video_info
from app.utils.disk_manager import DiskManager
from app.utils.gpu_check import get_device_info

logger = logging.getLogger(__name__)


class UpscaleWorker(QObject):
    """Worker that runs extract -> upscale -> encode in a background thread."""

    # phase: "extract" | "upscale" | "encode"
    progress = Signal(str, int, int)  # phase, current, total
    progress_percent = Signal(int)  # 0-100 overall
    eta_seconds = Signal(float)
    message = Signal(str)
    finished = Signal(bool, str)  # success, message or error
    started = Signal()

    def __init__(
        self,
        video_path: str | Path,
        output_path: str | Path,
        model_path: Optional[Path] = None,
    ):
        super().__init__()
        self.video_path = Path(video_path)
        self.output_path = Path(output_path)
        self.model_path = Path(model_path) if model_path else None
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        self._cancelled = False
        self.started.emit()
        start_time = time.perf_counter()

        try:
            info = get_video_info(self.video_path)
            if not info:
                self.finished.emit(False, "Could not read video info. Is FFmpeg installed?")
                return
            if info.total_frames <= 0:
                self.finished.emit(False, "Video has no frames or invalid duration.")
                return

            device_info = get_device_info()
            self.message.emit(f"Using device: {device_info.device_name}")

            # Use project temp_frames folder to avoid cluttering the video directory
            project_root = Path(__file__).resolve().parent.parent.parent
            temp_base = project_root / "temp_frames"
            disk = DiskManager(temp_base)
            temp_dir = disk.create_temp_frames_dir()
            temp_4k_dir = temp_dir.parent / (temp_dir.name + "_4k")

            # Phase 1: Extract frames
            self.message.emit("Extracting frames...")
            extractor = FrameExtractor()
            if not extractor.extract(self.video_path, temp_dir):
                disk.clean_temp_frames()
                self.finished.emit(False, "Frame extraction failed.")
                return
            if self._cancelled:
                disk.clean_temp_frames()
                self.finished.emit(False, "Cancelled.")
                return

            n_frames = FrameExtractor.count_frames(temp_dir)
            self.progress.emit("extract", n_frames, n_frames)
            self.progress_percent.emit(15)

            # Phase 2: Upscale
            self.message.emit("Upscaling with Real-ESRGAN...")
            total_frames = n_frames
            upscale_start = time.perf_counter()

            def upscale_progress(current: int, total: int) -> None:
                if total:
                    pct = 15 + int(75 * current / total)  # 15% -> 90%
                    self.progress.emit("upscale", current, total)
                    self.progress_percent.emit(pct)
                    if current > 0 and current < total:
                        elapsed = time.perf_counter() - upscale_start
                        rate = current / elapsed
                        remaining = (total - current) / rate
                        self.eta_seconds.emit(remaining)

            engine = UpscaleEngine(
                model_path=self.model_path,
                device=device_info.device,
                tile=512,
                tile_pad=32,
                batch_size=6,
                fp16=True,
                progress_callback=upscale_progress,
            )
            if not engine.upscale_frames(temp_dir, temp_4k_dir):
                disk.clean_temp_frames()
                if temp_4k_dir.exists():
                    import shutil
                    shutil.rmtree(temp_4k_dir, ignore_errors=True)
                self.finished.emit(False, "Upscaling failed. Check model path and GPU.")
                return
            if self._cancelled:
                disk.clean_temp_frames()
                if temp_4k_dir.exists():
                    import shutil
                    shutil.rmtree(temp_4k_dir, ignore_errors=True)
                self.finished.emit(False, "Cancelled.")
                return

            self.progress_percent.emit(90)

            # Phase 3: Encode
            self.message.emit("Encoding final video (NVENC H.265)...")
            encoder = Encoder(prefer_nvenc=True)
            if not encoder.encode(
                temp_4k_dir,
                self.output_path,
                fps=info.fps,
                width=3840,
                height=2160,
            ):
                disk.clean_temp_frames()
                if temp_4k_dir.exists():
                    import shutil
                    shutil.rmtree(temp_4k_dir, ignore_errors=True)
                self.finished.emit(False, "Encoding failed.")
                return
            if self._cancelled:
                disk.clean_temp_frames()
                if temp_4k_dir.exists():
                    import shutil
                    shutil.rmtree(temp_4k_dir, ignore_errors=True)
                self.finished.emit(False, "Cancelled.")
                return

            # Cleanup
            disk.clean_temp_frames()
            if temp_4k_dir.exists():
                import shutil
                shutil.rmtree(temp_4k_dir, ignore_errors=True)

            self.progress_percent.emit(100)
            elapsed = time.perf_counter() - start_time
            self.finished.emit(True, f"Done in {elapsed:.1f}s. Saved to:\n{self.output_path}")

        except Exception as e:
            logger.exception("Upscale pipeline error: %s", e)
            self.finished.emit(False, str(e))
