"""Headless UI tests for the Phase 1 Sortsmith desktop foundation."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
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


def test_main_window_initial_state(qt_app: QApplication) -> None:
    window = MainWindow()
    assert window.windowTitle() == "Sortsmith"
    assert window.minimumWidth() == 960
    assert window.minimumHeight() == 640
    assert window.page_stack.currentWidget() is window.pages["dashboard"]
    assert window.breadcrumb_label.text() == "Dashboard"
    assert window.sidebar.nav_items["dashboard"].isChecked()
    window.close()


def test_sidebar_navigation_switches_all_pages(qt_app: QApplication) -> None:
    window = MainWindow()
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


def test_explorer_and_history_tables_are_empty_with_expected_columns(qt_app: QApplication) -> None:
    window = MainWindow()

    explorer = window.pages["explorer"]
    explorer_headers = [
        explorer.table.horizontalHeaderItem(i).text() for i in range(explorer.table.columnCount())
    ]
    assert explorer_headers == ["Name", "Type", "Size", "Last Modified"]
    assert explorer.table.rowCount() == 0

    history = window.pages["history"]
    history_headers = [
        history.table.horizontalHeaderItem(i).text() for i in range(history.table.columnCount())
    ]
    assert history_headers == ["Operation", "Source", "Destination", "Date", "Status"]
    assert history.table.rowCount() == 0
    window.close()


def test_organizer_example_prompt_populates_input_and_notice_is_honest(qt_app: QApplication) -> None:
    window = MainWindow()
    window.navigate_to("organizer")
    organizer = window.pages["organizer"]

    assert len(organizer.prompt_buttons) == len(EXAMPLE_PROMPTS)
    organizer.prompt_buttons[0].click()
    assert organizer.instruction_input.toPlainText() == EXAMPLE_PROMPTS[0]

    organizer.generate_button.click()
    assert not window.notice_bar.isHidden()
    assert "Phases 5–6" in window.notice_label.text()
    window.close()


def test_placeholder_folder_selection_and_settings_show_notice(qt_app: QApplication) -> None:
    window = MainWindow()
    dashboard = window.pages["dashboard"]

    dashboard.select_folder_button.click()
    assert not window.notice_bar.isHidden()
    assert "Phase 2" in window.notice_label.text()

    window.sidebar.settings_button.click()
    assert not window.notice_bar.isHidden()
    assert "Settings" in window.notice_label.text()
    window.close()


def test_window_resizes_across_supported_dimensions(qt_app: QApplication) -> None:
    window = MainWindow()
    window.show()
    for width, height in [(960, 640), (1200, 760), (1440, 900)]:
        window.resize(width, height)
        qt_app.processEvents()
        for key in ("dashboard", "explorer", "organizer", "history"):
            window.navigate_to(key)
            qt_app.processEvents()
            assert window.page_stack.currentWidget() is window.pages[key]
    window.close()

