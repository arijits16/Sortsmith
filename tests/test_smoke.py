"""Smoke tests for the Phase 0 Sortsmith environment."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.main import create_main_window


def test_environment_creates_main_window() -> None:
    """Verify PySide6 initializes and constructs the Sortsmith window."""
    app = QApplication.instance() or QApplication([])
    assert app is not None

    window = create_main_window()
    assert window.windowTitle() == "Sortsmith"
    window.close()

