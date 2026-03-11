"""
Reusable progress widget with progress bar and ETA for CineUpscale AI.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QProgressBar,
    QGroupBox,
)


def format_eta(seconds: float) -> str:
    """Format seconds as Mm Ss or — if invalid."""
    if seconds <= 0 or seconds != seconds:
        return "—"
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m}m {s}s"


class ProgressWidget(QWidget):
    """Grouped progress bar, status text, and ETA label."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        group = QGroupBox("Progress")
        group_layout = QVBoxLayout(group)
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("font-weight: 500;")
        group_layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        group_layout.addWidget(self.progress_bar)
        self.eta_label = QLabel("ETA: —")
        self.eta_label.setStyleSheet("color: #666;")
        group_layout.addWidget(self.eta_label)
        layout.addWidget(group)

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_progress(self, value: int) -> None:
        self.progress_bar.setValue(value)

    def set_eta_seconds(self, seconds: float) -> None:
        self.eta_label.setText(f"ETA: {format_eta(seconds)}")

    def reset(self) -> None:
        self.progress_bar.setValue(0)
        self.eta_label.setText("ETA: —")
        self.status_label.setText("Ready")
