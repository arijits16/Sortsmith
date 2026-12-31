"""Application entry point for Sortsmith."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow, load_stylesheet
from app.utils.paths import APP_NAME, APP_VERSION


def create_main_window() -> MainWindow:
    """Create and configure the Sortsmith main window."""
    return MainWindow()


def main() -> int:
    """Initialize and run the Sortsmith desktop application."""
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    stylesheet = load_stylesheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)

    window = create_main_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
