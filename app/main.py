"""Minimal PySide6 entry point for Sortsmith."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget


def create_main_window() -> QMainWindow:
    """Create the initial placeholder Sortsmith window."""
    window = QMainWindow()
    window.setWindowTitle("Sortsmith")
    window.resize(520, 300)

    central_widget = QWidget(window)
    layout = QVBoxLayout(central_widget)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    title_label = QLabel("Welcome to Sortsmith", central_widget)
    title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    font = title_label.font()
    font.setPointSize(16)
    font.setBold(True)
    title_label.setFont(font)

    subtitle_label = QLabel("Less clutter. More structure.", central_widget)
    subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    layout.addWidget(title_label)
    layout.addWidget(subtitle_label)
    window.setCentralWidget(central_widget)
    return window


def main() -> int:
    """Initialize and run the Sortsmith desktop application."""
    app = QApplication(sys.argv)
    window = create_main_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

