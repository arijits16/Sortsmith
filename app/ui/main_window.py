"""Main Sortsmith desktop application shell."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.database.operation_repository import DEFAULT_DB_PATH, OperationRepository
from app.database.state_repository import StateRepository
from app.models.classification_result import BatchClassificationResult, OllamaStatus
from app.models.duplicate_group import DuplicateScanResult
from app.models.execution_result import ExecutionResult
from app.models.file_metadata import ScanResult
from app.models.operation_record import OperationStatus, OperationType
from app.models.organization_action import ActionType, ValidationStatus
from app.models.organization_plan import OrganizationPlan
from app.services.document_extractor import is_supported_extension
from app.services.ollama_client import DEFAULT_MODEL_NAME
from app.services.operation_executor import OperationExecutor
from app.services.undo_service import UndoService
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.explorer import FileExplorerPage
from app.ui.pages.history import ActivityHistoryPage
from app.ui.pages.organizer import AIOrganizerPage
from app.ui.widgets.about_dialog import AboutDialog
from app.ui.widgets.components import StatusBadge
from app.ui.widgets.confirm_dialog import ConfirmExecutionDialog
from app.ui.widgets.icons import render_brand_pixmap
from app.ui.widgets.sidebar import Sidebar
from app.ui.workers.classification_worker import OllamaStatusWorker
from app.ui.workers.execution_worker import ExecutionWorker
from app.ui.workers.planner_worker import PlannerWorker
from app.utils.paths import APP_NAME, get_resource_path

_THEME_PATH = get_resource_path("app/ui/styles/theme.qss")

_PAGE_TITLES: dict[str, str] = {
    "dashboard": "Dashboard",
    "explorer": "Explorer",
    "organizer": "AI Organizer",
    "history": "Activity History",
}


def load_stylesheet() -> str:
    """Load the Sortsmith light-theme QSS stylesheet."""
    if not _THEME_PATH.is_file():
        return ""
    return _THEME_PATH.read_text(encoding="utf-8")


class MainWindow(QMainWindow):
    """Top-level Sortsmith window housing the sidebar, header bar, and page stack."""

    def __init__(self, parent: QWidget | None = None, db_path: object = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(render_brand_pixmap(size=64)))
        self.resize(1200, 760)
        self.setMinimumSize(960, 640)
        db = db_path or DEFAULT_DB_PATH
        self.operation_repository = OperationRepository(db)
        self.state_repository = StateRepository(db)
        self.operation_executor = OperationExecutor(self.operation_repository)
        self.undo_service = UndoService(self.operation_repository)
        self._status_thread: QThread | None = None
        self._status_worker: OllamaStatusWorker | None = None
        self._planner_thread: QThread | None = None
        self._planner_worker: PlannerWorker | None = None
        self._exec_thread: QThread | None = None
        self._exec_worker: ExecutionWorker | None = None

        root = QWidget(self)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Fixed left sidebar
        self.sidebar = Sidebar(parent=root)
        self.sidebar.page_selected.connect(self.navigate_to)
        self.sidebar.settings_clicked.connect(
            lambda: self.show_notice(
                "Settings: configure the Ollama model in AI Organizer (default: qwen2.5:3b)."
            )
        )
        self.sidebar.about_clicked.connect(lambda: AboutDialog(self).exec())
        root_layout.addWidget(self.sidebar)

        # Right column: top bar + optional notice bar + stacked pages
        right_col = QWidget(root)
        right_col.setObjectName("ContentViewport")
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        right_layout.addWidget(self._build_top_bar(right_col))
        right_layout.addWidget(self._build_notice_bar(right_col))

        self.page_stack = QStackedWidget(right_col)
        self.pages: dict[str, QWidget] = {}
        self._register_pages()
        right_layout.addWidget(self.page_stack, 1)

        root_layout.addWidget(right_col, 1)
        self.setCentralWidget(root)

        self.navigate_to("dashboard")
        self._register_shortcuts()
        self._restore_persisted_state()
        self.refresh_history()
        self._check_startup_recovery()

    def _build_top_bar(self, parent: QWidget) -> QFrame:
        bar = QFrame(parent)
        bar.setObjectName("TopBar")
        bar.setFixedHeight(54)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(8)

        prefix = QLabel("Sortsmith", bar)
        prefix.setObjectName("TopBarSection")
        sep = QLabel("/", bar)
        sep.setObjectName("TopBarSection")
        self.breadcrumb_label = QLabel("Dashboard", bar)
        self.breadcrumb_label.setObjectName("TopBarBreadcrumb")

        layout.addWidget(prefix)
        layout.addWidget(sep)
        layout.addWidget(self.breadcrumb_label)
        layout.addStretch(1)

        self.ai_badge = StatusBadge(f"AI · {DEFAULT_MODEL_NAME}", variant="neutral", parent=bar)
        layout.addWidget(self.ai_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        return bar

    def _build_notice_bar(self, parent: QWidget) -> QFrame:
        self.notice_bar = QFrame(parent)
        self.notice_bar.setObjectName("NoticeBar")
        self.notice_bar.setVisible(False)

        layout = QHBoxLayout(self.notice_bar)
        layout.setContentsMargins(24, 8, 16, 8)
        layout.setSpacing(12)

        self.notice_label = QLabel("", self.notice_bar)
        self.notice_label.setObjectName("NoticeBarText")
        self.notice_label.setWordWrap(True)
        layout.addWidget(self.notice_label, 1)

        close_btn = QPushButton("Dismiss", self.notice_bar)
        close_btn.setObjectName("NoticeCloseButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.notice_bar.hide)
        layout.addWidget(close_btn)
        return self.notice_bar

    def _register_pages(self) -> None:
        dashboard = DashboardPage(self.page_stack)
        dashboard.navigate_requested.connect(self.navigate_to)
        dashboard.select_folder_requested.connect(self._on_dashboard_select_folder)

        explorer = FileExplorerPage(self.page_stack)
        explorer.notice_requested.connect(self.show_notice)
        explorer.scan_completed.connect(self._on_explorer_scan_completed)
        explorer.duplicates_completed.connect(self._on_explorer_duplicates_completed)
        explorer.classification_completed.connect(self._on_explorer_classification_completed)

        organizer = AIOrganizerPage(self.page_stack)
        organizer.generate_plan_requested.connect(self._on_generate_plan_requested)
        organizer.check_ollama_requested.connect(self.refresh_ollama_status)
        organizer.model_changed.connect(self._on_model_changed)
        organizer.plan_rejected.connect(
            lambda: self.show_notice("Proposed organization plan rejected. No files were changed.")
        )
        organizer.execute_plan_requested.connect(self._on_execute_plan_requested)
        organizer.cancel_execution_requested.connect(self._on_cancel_execution)

        history = ActivityHistoryPage(self.page_stack)
        history.undo_requested.connect(self._on_undo_requested)
        history.refresh_requested.connect(self.refresh_history)

        self.pages = {
            "dashboard": dashboard,
            "explorer": explorer,
            "organizer": organizer,
            "history": history,
        }
        for page in self.pages.values():
            self.page_stack.addWidget(page)

    def navigate_to(self, key: str) -> None:
        """Switch the active page without recreating the window."""
        page = self.pages.get(key)
        if page is None:
            return
        self.page_stack.setCurrentWidget(page)
        self.sidebar.set_active(key)
        self.breadcrumb_label.setText(_PAGE_TITLES.get(key, key.title()))

    def show_notice(self, message: str) -> None:
        """Display a non-blocking informational banner below the top bar."""
        self.notice_label.setText(message)
        self.notice_bar.setVisible(True)

    def _on_dashboard_select_folder(self) -> None:
        self.navigate_to("explorer")
        explorer = self.pages["explorer"]
        if isinstance(explorer, FileExplorerPage):
            explorer.choose_folder()

    def _on_model_changed(self, model_name: str) -> None:
        cleaned = model_name.strip() or DEFAULT_MODEL_NAME
        explorer = self.pages.get("explorer")
        if isinstance(explorer, FileExplorerPage):
            explorer.set_classification_model(cleaned)
        self.state_repository.set_preference("selected_model", cleaned)

    def _register_shortcuts(self) -> None:
        for index, key in enumerate(("dashboard", "explorer", "organizer", "history"), start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda k=key: self.navigate_to(k))

    def _restore_persisted_state(self) -> None:
        saved_model = self.state_repository.get_preference("selected_model")
        if saved_model:
            organizer = self.pages.get("organizer")
            if isinstance(organizer, AIOrganizerPage):
                organizer.model_selector.blockSignals(True)
                organizer.model_selector.setCurrentText(saved_model)
                organizer.model_selector.blockSignals(False)
            explorer = self.pages.get("explorer")
            if isinstance(explorer, FileExplorerPage):
                explorer.set_classification_model(saved_model)

        saved_workspace = self.state_repository.get_preference("last_workspace")
        last_scan_at = self.state_repository.get_preference("last_scan_at")
        if saved_workspace:
            dashboard = self.pages.get("dashboard")
            if isinstance(dashboard, DashboardPage):
                dashboard.set_workspace(saved_workspace, last_scan_at)

    def _check_startup_recovery(self) -> None:
        try:
            report = self.undo_service.inspect_incomplete_operations()
        except Exception:
            return
        if report.incomplete_count > 0:
            self.show_notice(
                f"Startup recovery inspected {report.incomplete_count} incomplete operation(s): "
                f"{report.resolved_count} resolved, {report.needs_attention_count} need manual review."
            )

    def _on_explorer_scan_completed(self, result: object) -> None:
        if not isinstance(result, ScanResult):
            return
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.state_repository.set_preference("last_workspace", result.root_path)
        self.state_repository.set_preference("last_scan_at", timestamp)
        supported_count = sum(1 for item in result.files if is_supported_extension(item.extension))
        dashboard = self.pages.get("dashboard")
        if isinstance(dashboard, DashboardPage):
            dashboard.set_workspace(result.root_path, timestamp)
            dashboard.update_scan_stats(
                file_count=result.file_count,
                total_size_bytes=result.total_size_bytes,
                supported_doc_count=supported_count,
                category_counts=result.category_counts,
                last_scan_text=timestamp,
            )

    def _on_explorer_duplicates_completed(self, result: object) -> None:
        if not isinstance(result, DuplicateScanResult):
            return
        dashboard = self.pages.get("dashboard")
        if isinstance(dashboard, DashboardPage):
            dashboard.update_duplicate_stats(result.group_count, result.total_extra_copies)

    def _on_explorer_classification_completed(self, batch: object) -> None:
        if not isinstance(batch, BatchClassificationResult):
            return
        self.state_repository.save_classifications(batch.results)
        dashboard = self.pages.get("dashboard")
        if isinstance(dashboard, DashboardPage):
            dashboard.update_classification_caption(
                batch.classified_count + batch.uncertain_count,
                len(batch.results),
            )

    def refresh_ollama_status(self, model_name: str | None = None) -> None:
        """Check local Ollama availability in a background thread."""
        if self._status_thread is not None:
            return
        organizer = self.pages.get("organizer")
        target = model_name or (
            organizer.selected_model if isinstance(organizer, AIOrganizerPage) else DEFAULT_MODEL_NAME
        )

        thread = QThread(self)
        worker = OllamaStatusWorker(model=target)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_ollama_status_ready)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_status_thread_cleaned_up)

        self._status_thread = thread
        self._status_worker = worker
        thread.start()

    def _on_ollama_status_ready(self, status: object) -> None:
        if not isinstance(status, OllamaStatus):
            return
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.apply_ollama_status(status)

        if status.available and status.model_available:
            self.ai_badge.setText(f"AI Ready · {status.configured_model}")
            self.ai_badge.set_variant("success")
        elif status.available:
            self.ai_badge.setText("AI Model Missing")
            self.ai_badge.set_variant("warning")
        else:
            self.ai_badge.setText("AI Offline")
            self.ai_badge.set_variant("neutral")

    def _on_status_thread_cleaned_up(self) -> None:
        self._status_thread = None
        self._status_worker = None

    def _on_generate_plan_requested(self, instruction: str) -> None:
        if not instruction:
            self.show_notice(
                "Enter natural-language organization instructions or choose an example prompt."
            )
            return

        if self._planner_thread is not None:
            self.show_notice("An organization plan is already being generated.")
            return

        explorer = self.pages.get("explorer")
        organizer = self.pages.get("organizer")
        if not isinstance(explorer, FileExplorerPage) or not isinstance(organizer, AIOrganizerPage):
            return

        if not explorer.selected_root or explorer.last_result is None:
            self.show_notice(
                "Select and scan a folder in Explorer before generating an organization plan."
            )
            return

        organizer.set_planning_busy(True)
        thread = QThread(self)
        worker = PlannerWorker(
            source_root=explorer.selected_root,
            instruction=instruction,
            files=explorer.scanned_files,
            classifications=explorer.cached_classifications,
            model=organizer.selected_model,
        )
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_plan_generated)
        worker.failed.connect(self._on_plan_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_planner_thread_cleaned_up)

        self._planner_thread = thread
        self._planner_worker = worker
        thread.start()

    def _on_plan_generated(self, plan: object) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_planning_busy(False)
            if isinstance(plan, OrganizationPlan):
                self.state_repository.save_plan_summary(plan)
                organizer.show_plan(plan)
                self.show_notice(
                    f"Generated proposal {plan.plan_id} ({plan.affected_count} move(s), "
                    f"{plan.skipped_count} skipped). Review only — no files were modified."
                )

    def _on_plan_failed(self, message: str) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_planning_busy(False)
        self.show_notice(f"Could not generate organization plan: {message}")

    def _on_planner_thread_cleaned_up(self) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_planning_busy(False)
        self._planner_thread = None
        self._planner_worker = None

    def refresh_history(self) -> None:
        try:
            records = self.operation_repository.list_all()
        except Exception as exc:
            self.show_notice(f"Unable to read operation journal: {exc}")
            return
        history = self.pages.get("history")
        if isinstance(history, ActivityHistoryPage):
            history.set_records(records)
        dashboard = self.pages.get("dashboard")
        if isinstance(dashboard, DashboardPage):
            dashboard.update_recent_activity(records)
            completed_moves = sum(
                1
                for r in records
                if r.operation_type is OperationType.MOVE
                and r.status is OperationStatus.COMPLETED
            )
            dashboard.update_organized_count(completed_moves)

    def _on_execute_plan_requested(self, plan: object) -> None:
        if not isinstance(plan, OrganizationPlan):
            return
        if self._exec_thread is not None:
            self.show_notice("An organization plan is already executing.")
            return

        move_count = sum(
            1
            for a in plan.actions
            if a.action_type is ActionType.MOVE
            and a.validation_status is ValidationStatus.VALIDATED
        )
        if move_count == 0:
            self.show_notice("No validated MOVE actions are available to execute.")
            return

        dialog = ConfirmExecutionDialog(
            plan_id=plan.plan_id,
            move_count=move_count,
            skipped_count=len(plan.actions) - move_count,
            root_folder=plan.source_root,
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_execution_busy(True, f"Executing 0/{move_count} validated moves...")

        thread = QThread(self)
        worker = ExecutionWorker(plan, self.operation_executor, approved=True)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_execution_progress)
        worker.finished.connect(self._on_execution_finished)
        worker.failed.connect(self._on_execution_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_exec_thread_cleaned_up)

        self._exec_thread = thread
        self._exec_worker = worker
        thread.start()

    def _on_cancel_execution(self) -> None:
        if self._exec_worker is not None:
            self._exec_worker.request_cancel()

    def _on_execution_progress(
        self, done: int, total: int, name: str, completed: int, failed: int
    ) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_execution_busy(
                True,
                f"Operation {done}/{total}: {name} · {completed} completed · {failed} failed",
            )

    def _on_execution_finished(self, result: object) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(result, ExecutionResult):
            summary = (
                f"Plan {result.plan_id} finished: {result.completed_count} moved, "
                f"{result.failed_count} failed, {result.skipped_count} skipped"
            )
            if result.needs_recovery_count:
                summary += f", {result.needs_recovery_count} need recovery"
            if result.cancelled:
                summary += " (cancelled safely between operations)"
            if isinstance(organizer, AIOrganizerPage):
                organizer.set_execution_busy(False, summary)
            self.show_notice(summary)
        self.refresh_history()

    def _on_execution_failed(self, message: str) -> None:
        organizer = self.pages.get("organizer")
        if isinstance(organizer, AIOrganizerPage):
            organizer.set_execution_busy(False, f"Execution failed: {message}")
        self.show_notice(f"Execution failed: {message}")
        self.refresh_history()

    def _on_exec_thread_cleaned_up(self) -> None:
        self._exec_thread = None
        self._exec_worker = None

    def _on_undo_requested(self, operation_id: str) -> None:
        result = self.undo_service.undo_operation(operation_id)
        self.show_notice(result.message)
        self.refresh_history()

    def closeEvent(self, event: QCloseEvent) -> None:
        explorer = self.pages.get("explorer")
        if isinstance(explorer, FileExplorerPage):
            explorer.shutdown_worker()
        if self._exec_worker is not None:
            self._exec_worker.request_cancel()
        for t in (self._status_thread, self._planner_thread, self._exec_thread):
            if t is not None:
                try:
                    if t.isRunning():
                        t.quit()
                        t.wait(3000)
                except RuntimeError:
                    pass
        self._status_thread = None
        self._status_worker = None
        self._planner_thread = None
        self._planner_worker = None
        self._exec_thread = None
        self._exec_worker = None
        super().closeEvent(event)
