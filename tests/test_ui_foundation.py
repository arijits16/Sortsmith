"""Headless UI tests for the Phase 1 Sortsmith desktop foundation."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow, load_stylesheet
from app.ui.pages.organizer import EXAMPLE_PROMPTS


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    stylesheet = load_stylesheet()
    assert stylesheet, "Expected theme.qss to load non-empty content"
    app.setStyleSheet(stylesheet)
    return app


def test_main_window_initial_state(qt_app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    assert window.windowTitle() == "Sortsmith"
    assert window.minimumWidth() == 960
    assert window.minimumHeight() == 640
    assert window.page_stack.currentWidget() is window.pages["dashboard"]
    assert window.breadcrumb_label.text() == "Dashboard"
    assert window.sidebar.nav_items["dashboard"].isChecked()
    window.close()


def test_sidebar_navigation_switches_all_pages(qt_app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    expected = [
        ("dashboard", "Dashboard"),
        ("explorer", "Explorer"),
        ("organizer", "AI Organizer"),
        ("history", "Activity History"),
    ]
    for key, title in expected:
        window.sidebar.nav_items[key].click()
        assert window.page_stack.currentWidget() is window.pages[key]
        assert window.sidebar.nav_items[key].isChecked()
        assert window.breadcrumb_label.text() == title
    window.close()


def test_explorer_and_history_tables_are_empty_with_expected_columns(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")

    explorer = window.pages["explorer"]
    explorer_headers = [
        explorer.table.horizontalHeaderItem(i).text() for i in range(explorer.table.columnCount())
    ]
    assert explorer_headers == ["Name", "Type", "Size", "Last Modified", "Location"]
    assert explorer.table.rowCount() == 0

    history = window.pages["history"]
    history_headers = [
        history.table.horizontalHeaderItem(i).text() for i in range(history.table.columnCount())
    ]
    assert history_headers == ["Operation", "Source", "Destination", "Date", "Status"]
    assert history.table.rowCount() == 0
    window.close()


def test_explorer_background_scan_and_filters(qt_app: QApplication, tmp_path: Path) -> None:
    scan_root = tmp_path / "scan_root"
    sub = scan_root / "docs"
    sub.mkdir(parents=True)
    (scan_root / "script.py").write_text("print(1)\n", encoding="utf-8")
    (sub / "report.pdf").write_bytes(b"%PDF-1.4")

    window = MainWindow(db_path=tmp_path / "db" / "test_journal.db")
    window.navigate_to("explorer")
    explorer = window.pages["explorer"]

    assert explorer.set_selected_folder(str(scan_root)) is True
    assert explorer.folder_path_input.text() == str(scan_root.resolve())
    assert explorer.scan_button.isEnabled()

    loop = QEventLoop()
    explorer.scan_completed.connect(lambda _res: loop.quit())
    QTimer.singleShot(5000, loop.quit)

    assert explorer.start_scan() is True
    assert explorer.is_scanning is True
    # Attempting to start a second concurrent scan must be blocked.
    assert explorer.start_scan() is False
    loop.exec()
    qt_app.processEvents()

    assert explorer.table.rowCount() == 2
    assert "2 files" in explorer.summary_label.text()

    explorer.search_input.setText("report")
    assert explorer.table.rowCount() == 1
    assert explorer.table.item(0, 0).text() == "report.pdf"

    explorer.search_input.clear()
    explorer.category_filter.setCurrentText("Code")
    assert explorer.table.rowCount() == 1
    assert explorer.table.item(0, 0).text() == "script.py"

    explorer.category_filter.setCurrentText("Videos")
    assert explorer.table.rowCount() == 0
    assert "No matching files" in explorer.empty_state.title_label.text()

    explorer.clear_filters()
    assert explorer.table.rowCount() == 2
    window.close()


def test_explorer_cancel_folder_dialog_preserves_state(qt_app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    explorer = window.pages["explorer"]
    assert explorer.set_selected_folder(str(tmp_path)) is True

    with patch("app.ui.pages.explorer.QFileDialog.getExistingDirectory", return_value=""):
        explorer.choose_folder()

    assert explorer.selected_root == str(tmp_path.resolve())
    window.close()


def test_organizer_example_prompt_populates_input_and_notice_is_honest(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    window.navigate_to("organizer")
    organizer = window.pages["organizer"]

    assert len(organizer.prompt_buttons) == len(EXAMPLE_PROMPTS)
    organizer.prompt_buttons[0].click()
    assert organizer.instruction_input.toPlainText() == EXAMPLE_PROMPTS[0]

    organizer.generate_button.click()
    assert not window.notice_bar.isHidden()
    assert "Explorer" in window.notice_label.text()
    window.close()


def test_placeholder_folder_selection_and_settings_show_notice(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    dashboard = window.pages["dashboard"]

    with patch("app.ui.pages.explorer.QFileDialog.getExistingDirectory", return_value=""):
        dashboard.select_folder_button.click()
    assert window.page_stack.currentWidget() is window.pages["explorer"]

    window.sidebar.settings_button.click()
    assert not window.notice_bar.isHidden()
    assert "Settings" in window.notice_label.text()
    window.close()


def test_window_resizes_across_supported_dimensions(qt_app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(db_path=tmp_path / "test_journal.db")
    window.show()
    for width, height in [(960, 640), (1200, 760), (1440, 900)]:
        window.resize(width, height)
        qt_app.processEvents()
        for key in ("dashboard", "explorer", "organizer", "history"):
            window.navigate_to(key)
            qt_app.processEvents()
            assert window.page_stack.currentWidget() is window.pages[key]
    window.close()

