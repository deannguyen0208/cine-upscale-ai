"""
CineUpscale AI - Main window with file selection, resolution detection,
progress bar, ETA, and non-blocking processing via QThread.
"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QLabel,
    QGroupBox,
    QFrame,
)

from app.core.video_info import get_video_info
from app.core.upscale_worker import UpscaleWorker
from app.utils.gpu_check import get_device_info

logger = logging.getLogger(__name__)


def _format_eta(seconds: float) -> str:
    if seconds <= 0 or seconds != seconds:
        return "—"
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m}m {s}s"


class MainWindow(QMainWindow):
    """Main application window for CineUpscale AI."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CineUpscale AI")
        self.setMinimumSize(520, 420)
        self.resize(560, 480)

        self._input_path: Path | None = None
        self._output_path: Path | None = None
        self._worker: UpscaleWorker | None = None
        self._thread: QThread | None = None

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)

        # Device info
        dev = get_device_info()
        dev_label = QLabel(f"Device: {dev.device_name}" + (f" ({dev.vram_gb} GB VRAM)" if dev.vram_gb else ""))
        dev_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(dev_label)

        # Input group
        input_group = QGroupBox("Input video")
        input_layout = QVBoxLayout(input_group)
        self._input_label = QLabel("No file selected")
        self._input_label.setWordWrap(True)
        self._input_label.setStyleSheet("color: #333;")
        input_layout.addWidget(self._input_label)
        self._resolution_label = QLabel("Resolution: —")
        self._resolution_label.setStyleSheet("color: #666; font-size: 12px;")
        input_layout.addWidget(self._resolution_label)
        btn_open = QPushButton("Select video file...")
        btn_open.clicked.connect(self._on_select_file)
        input_layout.addWidget(btn_open)
        layout.addWidget(input_group)

        # Output group
        output_group = QGroupBox("Output")
        output_layout = QVBoxLayout(output_group)
        self._output_label = QLabel("Output: (same folder as input, _4k.mp4)")
        self._output_label.setWordWrap(True)
        self._output_label.setStyleSheet("color: #333;")
        output_layout.addWidget(self._output_label)
        layout.addWidget(output_group)

        # Progress
        progress_group = QGroupBox("Progress")
        progress_layout = QVBoxLayout(progress_group)
        self._status_label = QLabel("Ready")
        self._status_label.setStyleSheet("font-weight: 500;")
        progress_layout.addWidget(self._status_label)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(True)
        progress_layout.addWidget(self._progress_bar)
        self._eta_label = QLabel("ETA: —")
        self._eta_label.setStyleSheet("color: #666;")
        progress_layout.addWidget(self._eta_label)
        layout.addWidget(progress_group)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self._btn_start = QPushButton("Start upscale")
        self._btn_start.setMinimumWidth(140)
        self._btn_start.clicked.connect(self._on_start)
        self._btn_start.setEnabled(False)
        btn_layout.addWidget(self._btn_start)
        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.setMinimumWidth(100)
        self._btn_cancel.clicked.connect(self._on_cancel)
        self._btn_cancel.setEnabled(False)
        btn_layout.addWidget(self._btn_cancel)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        layout.addStretch()
        self._update_ui_state()

    def _on_select_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select video",
            "",
            "Videos (*.mp4 *.mkv *.mov *.avi);;All files (*)",
        )
        if not path:
            return
        self._input_path = Path(path)
        self._input_label.setText(self._input_path.name)
        info = get_video_info(self._input_path)
        if info:
            self._resolution_label.setText(
                f"Resolution: {info.resolution_str} · {info.fps:.1f} fps · {info.total_frames} frames"
            )
            self._output_path = self._input_path.parent / (self._input_path.stem + "_4k.mp4")
            self._output_label.setText(f"Output: {self._output_path.name}")
        else:
            self._resolution_label.setText("Resolution: Could not detect (install FFmpeg)")
            self._output_path = self._input_path.parent / (self._input_path.stem + "_4k.mp4")
            self._output_label.setText(f"Output: {self._output_path.name}")
        self._btn_start.setEnabled(bool(self._input_path and self._output_path))
        self._update_ui_state()

    def _on_start(self) -> None:
        if not self._input_path or not self._output_path:
            return
        self._progress_bar.setValue(0)
        self._eta_label.setText("ETA: —")
        self._status_label.setText("Starting...")
        self._btn_start.setEnabled(False)
        self._btn_cancel.setEnabled(True)

        self._worker = UpscaleWorker(
            video_path=self._input_path,
            output_path=self._output_path,
        )
        self._thread = QThread()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress_percent.connect(self._on_progress_percent)
        self._worker.eta_seconds.connect(self._on_eta)
        self._worker.message.connect(self._on_message)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _on_cancel(self) -> None:
        if self._worker:
            self._worker.cancel()
            self._status_label.setText("Cancelling...")

    def _on_progress_percent(self, value: int) -> None:
        self._progress_bar.setValue(value)

    def _on_eta(self, seconds: float) -> None:
        self._eta_label.setText(f"ETA: {_format_eta(seconds)}")

    def _on_message(self, msg: str) -> None:
        self._status_label.setText(msg)

    def _on_finished(self, success: bool, message: str) -> None:
        self._btn_start.setEnabled(True)
        self._btn_cancel.setEnabled(False)
        self._eta_label.setText("ETA: —")
        if success:
            self._status_label.setText("Completed")
            QMessageBox.information(self, "CineUpscale AI", message)
        else:
            self._status_label.setText("Failed")
            QMessageBox.warning(self, "CineUpscale AI", f"Upscale failed:\n{message}")
        self._worker = None
        self._thread = None
        self._update_ui_state()

    def _update_ui_state(self) -> None:
        pass
