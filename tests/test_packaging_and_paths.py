"""Tests for Phase 9 application identity, resource paths, and About dialog."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from app.ui.main_window import MainWindow, load_stylesheet
from app.ui.widgets.about_dialog import AboutDialog
from app.utils.paths import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    get_app_data_dir,
    get_resource_path,
)


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(load_stylesheet())
    return app


def test_resource_and_data_paths_dev_mode() -> None:
    theme_path = get_resource_path("app/ui/styles/theme.qss")
    assert theme_path.is_file()
    assert get_app_data_dir().name == "data"


def test_resource_and_data_paths_frozen_mode(tmp_path: Path) -> None:
    with patch.object(sys, "frozen", True, create=True), patch.object(
        sys, "_MEIPASS", str(tmp_path), create=True
    ):
        assert get_resource_path("app/ui/styles/theme.qss") == (
            tmp_path / "app/ui/styles/theme.qss"
        )
        with patch.dict(os.environ, {"LOCALAPPDATA": str(tmp_path / "local")}):
            assert get_app_data_dir() == tmp_path / "local" / APP_NAME


def test_window_identity_and_about_dialog(qt_app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(db_path=tmp_path / "db.sqlite")
    assert window.windowTitle() == APP_NAME
    assert not window.windowIcon().isNull()

    dialog = AboutDialog(window)
    all_text = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert f"{APP_NAME} v{APP_VERSION}" in all_text
    assert APP_TAGLINE in all_text
    dialog.close()
    window.close()
