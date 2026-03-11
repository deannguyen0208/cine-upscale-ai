"""
GPU detection and CUDA availability for Real-ESRGAN.
Falls back to CPU if CUDA is not available.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class DeviceInfo:
    """Device information for upscaling."""

    device: str  # "cuda" or "cpu"
    device_name: str  # e.g. "NVIDIA GeForce RTX 3060 Ti" or "CPU"
    cuda_available: bool
    vram_gb: Optional[float] = None


def _get_cuda_info() -> Optional[DeviceInfo]:
    """Detect CUDA GPU and return device info. Returns None if CUDA unavailable."""
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        name = torch.cuda.get_device_name(0)
        # VRAM in GB
        vram_bytes = torch.cuda.get_device_properties(0).total_memory
        vram_gb = round(vram_bytes / (1024**3), 2)
        return DeviceInfo(
            device="cuda",
            device_name=name,
            cuda_available=True,
            vram_gb=vram_gb,
        )
    except Exception as e:
        logger.warning("CUDA detection failed: %s", e)
        return None


def get_device_info() -> DeviceInfo:
    """
    Get the best available device for upscaling.
    Prefers CUDA GPU; falls back to CPU.
    """
    cuda = _get_cuda_info()
    if cuda is not None:
        return cuda
    return DeviceInfo(
        device="cpu",
        device_name="CPU",
        cuda_available=False,
        vram_gb=None,
    )


def is_cuda_available() -> bool:
    """Return True if CUDA is available."""
    return get_device_info().cuda_available
