"""Application entry point for Sortsmith."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow, load_stylesheet


def create_main_window() -> MainWindow:
    """Create and configure the Sortsmith main window."""
    return MainWindow()


def main() -> int:
    """Initialize and run the Sortsmith desktop application."""
    app = QApplication(sys.argv)
    app.setApplicationName("Sortsmith")
    app.setOrganizationName("Sortsmith")
    stylesheet = load_stylesheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)

    window = create_main_window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
