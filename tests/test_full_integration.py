"""End-to-end integration tests for Phase 8 full UI and persistence workflow."""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QDialog

from app.database.state_repository import StateRepository
from app.ui.main_window import MainWindow, load_stylesheet


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(load_stylesheet())
    return app


def test_full_workflow_dashboard_persistence_and_undo(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "db" / "sortsmith_test.db"
    scan_root = tmp_path / "workspace"
    scan_root.mkdir()
    (scan_root / "invoice_jan.txt").write_text("Invoice total $120", encoding="utf-8")
    (scan_root / "invoice_copy.txt").write_text("Invoice total $120", encoding="utf-8")

    window = MainWindow(db_path=db_path)
    dashboard = window.pages["dashboard"]
    explorer = window.pages["explorer"]
    organizer = window.pages["organizer"]
    history = window.pages["history"]

    # 1. Scan workspace and verify Dashboard updates with real data.
    assert explorer.set_selected_folder(str(scan_root)) is True
    scan_loop = QEventLoop()
    explorer.scan_completed.connect(lambda _r: scan_loop.quit())
    QTimer.singleShot(5000, scan_loop.quit)
    explorer.start_scan()
    scan_loop.exec()
    qt_app.processEvents()

    assert dashboard.total_files_card.value_label.text() == "2"
    assert dashboard.workspace_path_label.text() == str(scan_root.resolve())

    # 2. Detect duplicates and verify Dashboard reflects real count.
    dup_loop = QEventLoop()
    explorer.duplicates_completed.connect(lambda _r: dup_loop.quit())
    QTimer.singleShot(5000, dup_loop.quit)
    explorer.find_duplicates_button.click()
    dup_loop.exec()
    qt_app.processEvents()

    assert dashboard.duplicates_card.value_label.text() == "1"

    # 3. Run mocked AI classification and verify persistence.
    fake_cls = json.dumps(
        {
            "category": "Finance",
            "subcategory": "Invoices",
            "explanation": "Invoice billing summary.",
            "confidence": 0.93,
            "uncertain": False,
        }
    )
    with patch("app.services.ollama_client.OllamaClient.chat", return_value=fake_cls):
        cls_loop = QEventLoop()
        explorer.classification_completed.connect(lambda _r: cls_loop.quit())
        QTimer.singleShot(5000, cls_loop.quit)
        explorer.classify_button.click()
        cls_loop.exec()
        qt_app.processEvents()

    saved_cls = StateRepository(db_path).load_classifications()
    assert len(saved_cls) == 2

    # 4. Generate organization plan via Organizer.
    window.navigate_to("organizer")
    organizer.instruction_input.setPlainText("Put Finance files into Finance")
    fake_intent = json.dumps(
        {
            "summary": "Move Finance files",
            "ambiguous": False,
            "warnings": [],
            "rules": [
                {
                    "target_folder": "Finance",
                    "categories": ["Finance"],
                    "keywords": [],
                    "extensions": [],
                    "description": "Financial records",
                }
            ],
        }
    )
    with patch("app.services.ollama_client.OllamaClient.chat", return_value=fake_intent):
        plan_loop = QEventLoop()
        organizer.plan_table.model().rowsInserted.connect(lambda *_: plan_loop.quit())
        QTimer.singleShot(5000, plan_loop.quit)
        organizer.generate_button.click()
        plan_loop.exec()
        qt_app.processEvents()

    assert organizer.current_plan is not None

    # 5. Approve & execute plan through mocked ConfirmExecutionDialog acceptance.
    with patch("app.ui.main_window.ConfirmExecutionDialog.exec", return_value=QDialog.DialogCode.Accepted):
        exec_loop = QEventLoop()
        history.refresh_requested.connect(exec_loop.quit)
        QTimer.singleShot(1500, exec_loop.quit)
        organizer.approve_execute_button.click()
        # Wait for worker thread to finish and populate history.
        while window._exec_thread is not None:
            qt_app.processEvents()

    qt_app.processEvents()
    assert (scan_root / "Finance" / "invoice_jan.txt").exists()
    assert history.table.rowCount() == 2
    assert dashboard.organized_card.value_label.text() == "2"
    assert dashboard.activity_stack.currentIndex() == 1

    # 6. Simulate restart and verify persisted workspace + history survive.
    window.close()
    restarted = MainWindow(db_path=db_path)
    assert restarted.pages["dashboard"].workspace_path_label.text() == str(scan_root.resolve())
    assert restarted.pages["history"].table.rowCount() == 2
    assert restarted.pages["dashboard"].organized_card.value_label.text() == "2"

    # 7. Undo one completed move from History.
    restarted.pages["history"].table.selectRow(0)
    restarted.pages["history"].undo_button.click()
    qt_app.processEvents()
    assert restarted.pages["dashboard"].organized_card.value_label.text() == "1"
    restarted.close()


def test_state_repository_handles_invalid_db_gracefully(tmp_path: Path) -> None:
    # Point db_path at an existing directory so sqlite3 cannot open it.
    bad_path = tmp_path / "not_a_file"
    bad_path.mkdir()
    repo = StateRepository(bad_path)
    assert repo.available is False
    assert repo.get_preference("missing", "fallback") == "fallback"
    repo.set_preference("key", "value")  # must not crash
    assert repo.load_classifications() == {}

