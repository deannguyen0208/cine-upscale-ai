"""
Real-ESRGAN upscaling with batch processing and GPU/CPU support.
Optimized for RTX 3060 Ti: tile=512, fp16=True, batch_size=6.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, List, Optional

logger = logging.getLogger(__name__)

# Defaults optimized for RTX 3060 Ti 8GB
DEFAULT_TILE = 512
DEFAULT_TILE_PAD = 32
DEFAULT_BATCH_SIZE = 6
DEFAULT_FP16 = True
TARGET_SIZE = 4  # 4x upscale to 4K from 1080p/720p


class UpscaleEngine:
    """
    Upscale frames using Real-ESRGAN.
    Uses tile=512, fp16=True, batch_size=6 to avoid VRAM overflow.
    """

    def __init__(
        self,
        model_path: Optional[Path] = None,
        device: str = "cuda",
        tile: int = DEFAULT_TILE,
        tile_pad: int = DEFAULT_TILE_PAD,
        batch_size: int = DEFAULT_BATCH_SIZE,
        fp16: bool = DEFAULT_FP16,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ):
        self.model_path = Path(model_path) if model_path else self._default_model_path()
        self.device = device
        self.tile = tile
        self.tile_pad = tile_pad
        self.batch_size = batch_size
        self.fp16 = fp16
        self.progress_callback = progress_callback
        self._upsampler = None

    @staticmethod
    def _default_model_path() -> Path:
        """Default path to RealESRGAN x4 model (project root / models)."""
        # Resolve relative to package: app/core -> project root
        base = Path(__file__).resolve().parent.parent.parent
        return base / "models" / "RealESRGAN_x4plus.pth"

    def _ensure_upsampler(self) -> bool:
        """Lazy-init Real-ESRGAN upsampler. Returns True on success."""
        if self._upsampler is not None:
            return True
        try:
            from realesrgan import RealESRGANer
            from basicsr.archs.rrdbnet_arch import RRDBNet

            model_path = str(self.model_path)
            if not Path(model_path).exists():
                # Try alternate name from README
                alt = self.model_path.parent / "realesrgan_x4.pth"
                if alt.exists():
                    model_path = str(alt)

            net = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=4)
            self._upsampler = RealESRGANer(
                scale=4,
                model_path=model_path,
                model=net,
                tile=self.tile,
                tile_pad=self.tile_pad,
                pre_pad=0,
                half=self.fp16 if self.device == "cuda" else False,
                device=self.device,
            )
            logger.info(
                "Real-ESRGAN loaded on %s (tile=%s, fp16=%s)",
                self.device,
                self.tile,
                self.fp16,
            )
            return True
        except Exception as e:
            logger.exception("Failed to load Real-ESRGAN: %s", e)
            return False

    def upscale_frames(
        self,
        input_dir: Path,
        output_dir: Path,
        pattern: str = "frame_%06d.png",
    ) -> bool:
        """
        Upscale all frame_XXXXXX.png in input_dir to output_dir (4x).
        Processes in batches; calls progress_callback(current, total) if set.
        """
        if not self._ensure_upsampler():
            return False

        output_dir.mkdir(parents=True, exist_ok=True)
        frames = sorted(input_dir.glob("frame_*.png"))
        total = len(frames)
        if total == 0:
            logger.warning("No frames found in %s", input_dir)
            return False

        import cv2

        processed = 0
        for i in range(0, total, self.batch_size):
            batch_paths = frames[i : i + self.batch_size]
            for fp in batch_paths:
                img = cv2.imread(str(fp), cv2.IMREAD_UNCHANGED)
                if img is None:
                    logger.warning("Failed to read %s", fp)
                    continue
                try:
                    out, _ = self._upsampler.enhance(img, outscale=TARGET_SIZE)
                    out_name = fp.name
                    out_path = output_dir / out_name
                    cv2.imwrite(str(out_path), out)
                    processed += 1
                    if self.progress_callback:
                        self.progress_callback(processed, total)
                except Exception as e:
                    logger.warning("Upscale failed for %s: %s", fp, e)
                    continue

        if self.progress_callback:
            self.progress_callback(total, total)
        logger.info("Upscaled %d frames to %s", total, output_dir)
        return True

    def upscale_image_list(
        self,
        image_paths: List[Path],
        output_dir: Path,
    ) -> bool:
        """Upscale a list of images into output_dir (same filenames)."""
        if not self._ensure_upsampler():
            return False

        output_dir.mkdir(parents=True, exist_ok=True)
        total = len(image_paths)
        import cv2

        for i in range(0, total, self.batch_size):
            batch = image_paths[i : i + self.batch_size]
            for fp in batch:
                img = cv2.imread(str(fp), cv2.IMREAD_UNCHANGED)
                if img is None:
                    continue
                try:
                    out, _ = self._upsampler.enhance(img, outscale=TARGET_SIZE)
                    cv2.imwrite(str(output_dir / fp.name), out)
                except Exception as e:
                    logger.warning("Upscale failed for %s: %s", fp, e)
            if self.progress_callback:
                self.progress_callback(min(i + self.batch_size, total), total)
        if self.progress_callback:
            self.progress_callback(total, total)
        return True
