"""File Explorer page with native folder selection and background scanning."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.classification_result import BatchClassificationResult
from app.models.duplicate_group import DuplicateDetectionStatus, DuplicateScanResult
from app.models.extraction_result import ExtractionResult
from app.models.file_metadata import (
    FILE_CATEGORIES,
    FileMetadata,
    ScanResult,
    format_file_size,
)
from app.services.filesystem_scanner import validate_scan_root
from app.services.ollama_client import DEFAULT_MODEL_NAME
from app.ui.widgets.classification_panel import ClassificationPanel
from app.ui.widgets.components import (
    CardFrame,
    SearchInput,
    StatusBadge,
    make_primary_button,
    make_secondary_button,
)
from app.ui.widgets.duplicate_panel import DuplicatePanel
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.extraction_panel import ExtractionPanel
from app.ui.widgets.icons import render_icon
from app.ui.widgets.page_header import PageHeader
from app.ui.workers.classification_worker import ClassificationWorker
from app.ui.workers.duplicate_worker import DuplicateWorker
from app.ui.workers.extraction_worker import ExtractionWorker
from app.ui.workers.scan_worker import ScanWorker

logger = logging.getLogger(__name__)

_CATEGORY_ICONS: dict[str, str] = {
    "Documents": "file",
    "Spreadsheets": "file",
    "Presentations": "file",
    "Images": "image",
    "Videos": "video",
    "Audio": "file",
    "Archives": "archive",
    "Code": "code",
    "Other": "box",
}


class FileExplorerPage(QWidget):
    """Structured file browser supporting read-only recursive background scans."""

    notice_requested = Signal(str)
    scan_completed = Signal(object)
    extraction_completed = Signal(object)
    duplicates_completed = Signal(object)
    classification_completed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._selected_root: str = ""
        self._last_result: ScanResult | None = None
        self._last_duplicate_result: DuplicateScanResult | None = None
        self._last_classification_result: BatchClassificationResult | None = None
        self._classification_model: str = DEFAULT_MODEL_NAME
        self._extraction_cache: dict[str, ExtractionResult] = {}
        self._all_files: list[FileMetadata] = []
        self._displayed_files: list[FileMetadata] = []
        self._scan_thread: QThread | None = None
        self._scan_worker: ScanWorker | None = None
        self._is_scanning: bool = False
        self._extraction_thread: QThread | None = None
        self._extraction_worker: ExtractionWorker | None = None
        self._extracting_path: str | None = None
        self._dup_thread: QThread | None = None
        self._dup_worker: DuplicateWorker | None = None
        self._is_detecting_duplicates: bool = False
        self._cls_thread: QThread | None = None
        self._cls_worker: ClassificationWorker | None = None
        self._is_classifying: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Header
        header = PageHeader(
            "File Explorer",
            "Select a local folder to recursively inspect files and read-only metadata.",
            self,
        )
        self.select_folder_button = make_secondary_button("Select Folder", "folder", header)
        self.select_folder_button.clicked.connect(self.choose_folder)
        header.add_action(self.select_folder_button)

        self.scan_button = make_primary_button("Scan Folder", "search", header)
        self.scan_button.setEnabled(False)
        self.scan_button.clicked.connect(self.start_scan)
        header.add_action(self.scan_button)

        self.find_duplicates_button = make_secondary_button("Find Duplicates", "copy", header)
        self.find_duplicates_button.setEnabled(False)
        self.find_duplicates_button.clicked.connect(self.start_duplicate_detection)
        header.add_action(self.find_duplicates_button)

        self.classify_button = make_secondary_button("Classify Files", "sparkles", header)
        self.classify_button.setEnabled(False)
        self.classify_button.clicked.connect(self.start_classification)
        header.add_action(self.classify_button)

        self.cancel_button = make_secondary_button("Cancel", parent=header)
        self.cancel_button.setVisible(False)
        self.cancel_button.clicked.connect(self._cancel_active_task)
        header.add_action(self.cancel_button)

        layout.addWidget(header)

        # Toolbar card: folder path + search + category filter
        toolbar_card = CardFrame(self)
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(16, 14, 16, 14)
        toolbar_layout.setSpacing(10)

        self.folder_path_input = QLineEdit(toolbar_card)
        self.folder_path_input.setObjectName("FolderPathInput")
        self.folder_path_input.setReadOnly(True)
        self.folder_path_input.setPlaceholderText("No folder selected — click Select Folder to begin")
        toolbar_layout.addWidget(self.folder_path_input)

        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(10)

        self.search_input = SearchInput("Search discovered files by name...", toolbar_card)
        self.search_input.textChanged.connect(self._apply_filters)
        filter_row.addWidget(self.search_input, 1)

        self.category_filter = QComboBox(toolbar_card)
        self.category_filter.setObjectName("FilterCombo")
        self.category_filter.addItems(["All Categories", *FILE_CATEGORIES])
        self.category_filter.currentTextChanged.connect(self._apply_filters)
        filter_row.addWidget(self.category_filter)

        toolbar_layout.addLayout(filter_row)

        # Scan progress indicator (hidden when idle)
        self.progress_container = QWidget(toolbar_card)
        progress_layout = QVBoxLayout(self.progress_container)
        progress_layout.setContentsMargins(0, 4, 0, 0)
        progress_layout.setSpacing(4)

        self.progress_label = QLabel("Scanning...", self.progress_container)
        self.progress_label.setObjectName("MutedText")
        progress_layout.addWidget(self.progress_label)

        self.progress_bar = QProgressBar(self.progress_container)
        self.progress_bar.setObjectName("ScanProgress")
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(4)
        progress_layout.addWidget(self.progress_bar)

        self.progress_container.setVisible(False)
        toolbar_layout.addWidget(self.progress_container)

        layout.addWidget(toolbar_card)

        # Summary row
        summary_row = QHBoxLayout()
        summary_row.setContentsMargins(2, 0, 2, 0)
        summary_row.setSpacing(10)

        self.summary_label = QLabel("No scan results yet.", self)
        self.summary_label.setObjectName("ScanSummaryText")
        summary_row.addWidget(self.summary_label, 1)

        self.warning_badge = StatusBadge("", variant="warning", parent=self)
        self.warning_badge.setVisible(False)
        summary_row.addWidget(self.warning_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(summary_row)

        # Table card with empty state below header when no rows are shown
        table_card = CardFrame(self)
        table_card_layout = QVBoxLayout(table_card)
        table_card_layout.setContentsMargins(1, 1, 1, 1)
        table_card_layout.setSpacing(0)

        self.table = QTableWidget(0, 5, table_card)
        self.table.setObjectName("DataTable")
        self.table.setHorizontalHeaderLabels(
            ["Name", "Type", "Size", "Last Modified", "Location"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setSortingEnabled(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)

        header_view = self.table.horizontalHeader()
        header_view.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setFixedHeight(36)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table_card_layout.addWidget(self.table)

        self.body_stack = QStackedWidget(table_card)
        self.empty_state = EmptyState(
            "folder",
            "No folder selected",
            "Choose a local directory to browse its files, inspect metadata, and filter by category.",
            self.body_stack,
        )
        self.empty_action_button = make_primary_button("Select Folder", "folder", self.empty_state)
        self.empty_action_button.clicked.connect(self.choose_folder)
        self.empty_state.add_action(self.empty_action_button)

        self.body_stack.addWidget(self.empty_state)
        self.body_stack.addWidget(QWidget(self.body_stack))
        self.body_stack.setCurrentIndex(0)

        table_card_layout.addWidget(self.body_stack, 1)
        self._table_card_layout = table_card_layout
        layout.addWidget(table_card, 1)

        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)

        # Document content extraction preview panel (explicitly triggered by user)
        self.extraction_panel = ExtractionPanel(self)
        self.extraction_panel.extract_requested.connect(self.start_extraction)
        self.extraction_panel.setVisible(False)
        layout.addWidget(self.extraction_panel)

        # Read-only duplicate groups panel (shown when user runs Find Duplicates)
        self.duplicate_panel = DuplicatePanel(self)
        self.duplicate_panel.close_requested.connect(lambda: self.duplicate_panel.setVisible(False))
        self.duplicate_panel.setVisible(False)
        layout.addWidget(self.duplicate_panel)

        # Read-only AI classification panel (shown when user runs Classify Files)
        self.classification_panel = ClassificationPanel(self)
        self.classification_panel.close_requested.connect(
            lambda: self.classification_panel.setVisible(False)
        )
        self.classification_panel.setVisible(False)
        layout.addWidget(self.classification_panel)

    @property
    def selected_root(self) -> str:
        return self._selected_root

    @property
    def is_scanning(self) -> bool:
        return self._is_scanning

    @property
    def last_result(self) -> ScanResult | None:
        return self._last_result

    @property
    def scanned_files(self) -> tuple[FileMetadata, ...]:
        return tuple(self._all_files)

    @property
    def cached_classifications(self) -> dict[str, object]:
        if self._last_classification_result is None:
            return {}
        return {r.source_path: r for r in self._last_classification_result.results}

    def choose_folder(self) -> None:
        """Open a native folder selection dialog without altering state on cancel."""
        if self._is_scanning:
            self.notice_requested.emit("A scan is currently running. Cancel or wait before changing folders.")
            return

        start_dir = self._selected_root or str(Path.home())
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select Folder to Scan",
            start_dir,
            QFileDialog.Option.ShowDirsOnly,
        )
        if not selected:
            return
        self.set_selected_folder(selected)

    def set_selected_folder(self, folder_path: str) -> bool:
        """Validate and set the active scan folder path."""
        if self._is_scanning:
            return False

        try:
            validated = validate_scan_root(folder_path)
        except (ValueError, FileNotFoundError, NotADirectoryError, OSError) as exc:
            self.notice_requested.emit(str(exc))
            return False

        self._selected_root = str(validated)
        self.folder_path_input.setText(self._selected_root)
        self.scan_button.setEnabled(True)

        # Clear stale results only when switching to a newly selected folder.
        self._last_result = None
        self._last_duplicate_result = None
        self._last_classification_result = None
        self._extraction_cache.clear()
        self._all_files = []
        self.find_duplicates_button.setEnabled(False)
        self.classify_button.setEnabled(False)
        self.duplicate_panel.setVisible(False)
        self.classification_panel.setVisible(False)
        self._set_table_rows([])
        self.summary_label.setText("Folder selected. Click Scan Folder to discover files.")
        self.warning_badge.setVisible(False)
        self._show_empty_state(
            "search",
            "Ready to scan",
            f"Click Scan Folder to recursively inspect files inside {validated.name or self._selected_root}.",
            button_text="Scan Folder",
            button_action=self.start_scan,
        )
        return True

    def start_scan(self) -> bool:
        """Launch a background read-only scan of the selected folder."""
        if self._is_scanning:
            self.notice_requested.emit("A scan is already in progress.")
            return False

        try:
            validated = validate_scan_root(self._selected_root)
        except (ValueError, FileNotFoundError, NotADirectoryError, OSError) as exc:
            self.notice_requested.emit(str(exc))
            return False

        self._is_scanning = True
        self.select_folder_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.find_duplicates_button.setEnabled(False)
        self.cancel_button.setVisible(True)
        self.progress_container.setVisible(True)
        self.progress_label.setText("Starting scan...")
        self.warning_badge.setVisible(False)

        thread = QThread(self)
        worker = ScanWorker(str(validated))
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_scan_progress)
        worker.finished.connect(self._on_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_thread_cleaned_up)

        self._scan_thread = thread
        self._scan_worker = worker
        thread.start()
        return True

    def cancel_scan(self) -> None:
        """Request cooperative cancellation of the active scan."""
        if self._scan_worker is not None and self._is_scanning:
            self.progress_label.setText("Cancelling scan...")
            self._scan_worker.request_cancel()

    @property
    def is_detecting_duplicates(self) -> bool:
        return self._is_detecting_duplicates

    @property
    def last_duplicate_result(self) -> DuplicateScanResult | None:
        return self._last_duplicate_result

    @property
    def is_classifying(self) -> bool:
        return self._is_classifying

    @property
    def classification_model(self) -> str:
        return self._classification_model

    def set_classification_model(self, model_name: str) -> None:
        """Update the configured Ollama model used for batch classification."""
        cleaned = model_name.strip()
        if cleaned:
            self._classification_model = cleaned

    def _cancel_active_task(self) -> None:
        if self._is_scanning:
            self.cancel_scan()
        elif self._is_detecting_duplicates:
            self.cancel_duplicate_detection()
        elif self._is_classifying:
            self.cancel_classification()

    def start_classification(self) -> bool:
        """Run sequential local Ollama classification on the scanned files."""
        if self._is_classifying:
            self.notice_requested.emit("File classification is already in progress.")
            return False
        if self._is_scanning or self._is_detecting_duplicates:
            self.notice_requested.emit("Wait for the current task to finish before classifying.")
            return False
        if not self._all_files:
            self.notice_requested.emit("Scan a folder before running classification.")
            return False

        self._is_classifying = True
        self.select_folder_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.find_duplicates_button.setEnabled(False)
        self.classify_button.setEnabled(False)
        self.cancel_button.setVisible(True)
        self.progress_container.setVisible(True)
        self.progress_bar.setRange(0, len(self._all_files))
        self.progress_bar.setValue(0)
        self.progress_label.setText(
            f"Classifying 0/{len(self._all_files)} files with {self._classification_model}..."
        )

        thread = QThread(self)
        worker = ClassificationWorker(
            self._all_files,
            model=self._classification_model,
            extraction_cache=self._extraction_cache,
        )
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_classification_progress)
        worker.finished.connect(self._on_classification_finished)
        worker.failed.connect(self._on_classification_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_classification_thread_cleaned_up)

        self._cls_thread = thread
        self._cls_worker = worker
        thread.start()
        return True

    def cancel_classification(self) -> None:
        if self._cls_worker is not None and self._is_classifying:
            self.progress_label.setText("Cancelling classification...")
            self._cls_worker.request_cancel()

    def _on_classification_progress(self, done: int, total: int, filename: str) -> None:
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(done)
        self.progress_label.setText(f"Classifying... {done}/{total} ({filename})")

    def _on_classification_finished(self, result: object) -> None:
        if not isinstance(result, BatchClassificationResult):
            self._on_classification_failed("Classifier returned an unexpected result.")
            return

        self._reset_classification_ui()
        self._last_classification_result = result
        self.classification_panel.show_result(result)
        self.classification_panel.setVisible(True)

        if result.failed_count:
            self.notice_requested.emit(
                f"Classification finished with {result.failed_count} failed item(s). "
                "Ensure Ollama is running and the selected model is installed."
            )
        elif result.cancelled:
            self.notice_requested.emit(
                f"Classification cancelled after {len(result.results)} file(s)."
            )

        self.classification_completed.emit(result)

    def _on_classification_failed(self, message: str) -> None:
        logger.error("Classification worker failed: %s", message)
        self._reset_classification_ui()
        self.notice_requested.emit(f"Classification failed: {message}")

    def _reset_classification_ui(self) -> None:
        self._is_classifying = False
        self.progress_bar.setRange(0, 0)
        self.progress_container.setVisible(False)
        self.cancel_button.setVisible(False)
        self.select_folder_button.setEnabled(True)
        self.scan_button.setEnabled(bool(self._selected_root))
        self.find_duplicates_button.setEnabled(len(self._all_files) >= 2)
        self.classify_button.setEnabled(bool(self._all_files))

    def _on_classification_thread_cleaned_up(self) -> None:
        self._reset_classification_ui()
        self._cls_thread = None
        self._cls_worker = None

    def start_duplicate_detection(self) -> bool:
        """Run read-only SHA-256 duplicate detection on the last scanned files."""
        if self._is_detecting_duplicates:
            self.notice_requested.emit("Duplicate detection is already in progress.")
            return False
        if self._is_scanning:
            self.notice_requested.emit("Wait for the current folder scan to finish first.")
            return False
        if not self._selected_root or self._last_result is None or not self._all_files:
            self.notice_requested.emit("Scan a folder before running duplicate detection.")
            return False

        self._is_detecting_duplicates = True
        self.select_folder_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.find_duplicates_button.setEnabled(False)
        self.cancel_button.setVisible(True)
        self.progress_container.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.progress_label.setText("Grouping files by size...")

        thread = QThread(self)
        worker = DuplicateWorker(self._selected_root, self._all_files)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_duplicate_progress)
        worker.finished.connect(self._on_duplicate_finished)
        worker.failed.connect(self._on_duplicate_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_duplicate_thread_cleaned_up)

        self._dup_thread = thread
        self._dup_worker = worker
        thread.start()
        return True

    def cancel_duplicate_detection(self) -> None:
        """Request cooperative cancellation of active duplicate hashing."""
        if self._dup_worker is not None and self._is_detecting_duplicates:
            self.progress_label.setText("Cancelling duplicate check...")
            self._dup_worker.request_cancel()

    def _on_duplicate_progress(self, hashed: int, total: int, filename: str) -> None:
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(hashed)
        self.progress_label.setText(f"Hashing potential duplicates... {hashed}/{total} ({filename})")

    def _on_duplicate_finished(self, result: object) -> None:
        if not isinstance(result, DuplicateScanResult):
            self._on_duplicate_failed("Duplicate detector returned an unexpected result.")
            return

        self._reset_duplicate_ui()
        self._last_duplicate_result = result
        self.duplicate_panel.show_result(result)
        self.duplicate_panel.setVisible(True)

        if result.errors:
            count = len(result.errors)
            self.notice_requested.emit(
                f"Duplicate check finished with {count} skipped/changed item(s)."
            )
        elif result.status is DuplicateDetectionStatus.CANCELLED:
            self.notice_requested.emit(
                f"Duplicate check cancelled after hashing {result.files_hashed} file(s)."
            )

        self.duplicates_completed.emit(result)

    def _on_duplicate_failed(self, message: str) -> None:
        logger.error("Duplicate detection failed: %s", message)
        self._reset_duplicate_ui()
        self.notice_requested.emit(f"Duplicate detection failed: {message}")

    def _reset_duplicate_ui(self) -> None:
        self._is_detecting_duplicates = False
        self.progress_bar.setRange(0, 0)
        self.progress_container.setVisible(False)
        self.cancel_button.setVisible(False)
        self.select_folder_button.setEnabled(True)
        self.scan_button.setEnabled(bool(self._selected_root))
        self.find_duplicates_button.setEnabled(len(self._all_files) >= 2)

    def _on_duplicate_thread_cleaned_up(self) -> None:
        self._reset_duplicate_ui()
        self._dup_thread = None
        self._dup_worker = None

    def shutdown_worker(self) -> None:
        """Safely stop and wait for any running scan or extraction thread during close."""
        worker = self._scan_worker
        thread = self._scan_thread
        if worker is not None:
            worker.request_cancel()
        if thread is not None:
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(3000)
            except RuntimeError:
                pass
        self._scan_worker = None
        self._scan_thread = None
        self._is_scanning = False

        ext_thread = self._extraction_thread
        if ext_thread is not None:
            try:
                if ext_thread.isRunning():
                    ext_thread.quit()
                    ext_thread.wait(3000)
            except RuntimeError:
                pass
        self._extraction_worker = None
        self._extraction_thread = None
        self._extracting_path = None

        dup_worker = self._dup_worker
        dup_thread = self._dup_thread
        if dup_worker is not None:
            dup_worker.request_cancel()
        if dup_thread is not None:
            try:
                if dup_thread.isRunning():
                    dup_thread.quit()
                    dup_thread.wait(3000)
            except RuntimeError:
                pass
        self._dup_worker = None
        self._dup_thread = None
        self._is_detecting_duplicates = False

        cls_worker = self._cls_worker
        cls_thread = self._cls_thread
        if cls_worker is not None:
            cls_worker.request_cancel()
        if cls_thread is not None:
            try:
                if cls_thread.isRunning():
                    cls_thread.quit()
                    cls_thread.wait(3000)
            except RuntimeError:
                pass
        self._cls_worker = None
        self._cls_thread = None
        self._is_classifying = False

    @property
    def is_extracting(self) -> bool:
        return self._extracting_path is not None

    def start_extraction(self, file_path: str) -> bool:
        """Extract text from `file_path` on a background thread."""
        if not file_path:
            return False
        if self._extracting_path == file_path:
            self.notice_requested.emit("Text extraction is already running for this file.")
            return False
        if self._extracting_path is not None:
            self.notice_requested.emit(
                "Please wait for the current document extraction to finish."
            )
            return False

        self._extracting_path = file_path
        self.extraction_panel.setVisible(True)
        self.extraction_panel.show_loading(file_path)

        thread = QThread(self)
        worker = ExtractionWorker(file_path)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_extraction_finished)
        worker.failed.connect(self._on_extraction_failed)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_extraction_thread_cleaned_up)

        self._extraction_thread = thread
        self._extraction_worker = worker
        thread.start()
        return True

    def _on_table_selection_changed(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.extraction_panel.setVisible(False)
            self.extraction_panel.set_selected_file(None)
            return
        row_index = rows[0].row()
        if 0 <= row_index < len(self._displayed_files):
            meta = self._displayed_files[row_index]
            self.extraction_panel.setVisible(True)
            self.extraction_panel.set_selected_file(
                meta,
                is_extracting=(self._extracting_path == meta.path),
            )

    def _on_extraction_finished(self, result: object) -> None:
        if not isinstance(result, ExtractionResult):
            self._on_extraction_failed("Extractor returned an unexpected result.")
            return
        self._extracting_path = None
        self._extraction_cache[result.source_path] = result
        self.extraction_panel.setVisible(True)
        self.extraction_panel.show_result(result)
        self.extraction_completed.emit(result)

    def _on_extraction_failed(self, message: str) -> None:
        logger.error("Document extraction worker failed: %s", message)
        self._extracting_path = None
        self.extraction_panel.setVisible(True)
        self.extraction_panel.show_error(message)
        self.notice_requested.emit(f"Document extraction failed: {message}")

    def _on_extraction_thread_cleaned_up(self) -> None:
        self._extracting_path = None
        self._extraction_thread = None
        self._extraction_worker = None

    def _on_scan_progress(self, count: int, current_dir: str) -> None:
        folder_name = Path(current_dir).name or current_dir
        noun = "file" if count == 1 else "files"
        self.progress_label.setText(f"Scanning... {count} {noun} discovered ({folder_name})")

    def _on_scan_finished(self, result: object) -> None:
        if not isinstance(result, ScanResult):
            self._on_scan_failed("Scanner returned an unexpected result.")
            return

        self._reset_scan_ui()
        self._last_result = result
        self._last_duplicate_result = None
        self._last_classification_result = None
        self._extraction_cache.clear()
        self._all_files = list(result.files)
        self.duplicate_panel.setVisible(False)
        self.classification_panel.setVisible(False)
        self.find_duplicates_button.setEnabled(len(self._all_files) >= 2)
        self.classify_button.setEnabled(bool(self._all_files))
        self._apply_filters()

        if result.errors:
            count = len(result.errors)
            self.warning_badge.setText(f"{count} read error{'s' if count != 1 else ''}")
            self.warning_badge.setVisible(True)
            first = result.errors[0]
            self.notice_requested.emit(
                f"Scan completed with {count} skipped/inaccessible item(s). "
                f"First error ({first.error_type}): {first.path}"
            )
        elif result.cancelled:
            self.warning_badge.setText("Cancelled")
            self.warning_badge.setVisible(True)
            self.notice_requested.emit(
                f"Scan cancelled after discovering {result.file_count} file(s)."
            )
        else:
            self.warning_badge.setVisible(False)

        self.scan_completed.emit(result)

    def _on_scan_failed(self, message: str) -> None:
        logger.error("Filesystem scan failed: %s", message)
        self._reset_scan_ui()
        self.summary_label.setText("Scan failed.")
        self.warning_badge.setText("Error")
        self.warning_badge.setVisible(True)
        self.notice_requested.emit(f"Could not scan folder: {message}")

    def _reset_scan_ui(self) -> None:
        self._is_scanning = False
        self.select_folder_button.setEnabled(True)
        self.scan_button.setEnabled(bool(self._selected_root))
        self.cancel_button.setVisible(False)
        self.progress_container.setVisible(False)

    def _on_thread_cleaned_up(self) -> None:
        self._reset_scan_ui()
        self._scan_thread = None
        self._scan_worker = None

    def _apply_filters(self) -> None:
        if self._last_result is None:
            return

        query = self.search_input.text().strip().casefold()
        category = self.category_filter.currentText()

        filtered = [
            item
            for item in self._all_files
            if (category == "All Categories" or item.category == category)
            and (not query or query in item.name.casefold())
        ]

        self._set_table_rows(filtered)
        self._update_summary(filtered)

        if not self._all_files:
            self._show_empty_state(
                "folder",
                "No files found",
                "The selected folder does not contain any readable files.",
                button_text="Scan Again",
                button_action=self.start_scan,
            )
        elif not filtered:
            self._show_empty_state(
                "search",
                "No matching files",
                "No discovered files match your current search or category filter.",
                button_text="Clear Filters",
                button_action=self.clear_filters,
            )

    def clear_filters(self) -> None:
        """Reset search query and category filter."""
        self.search_input.clear()
        self.category_filter.setCurrentIndex(0)

    def _update_summary(self, visible_files: list[FileMetadata]) -> None:
        assert self._last_result is not None
        total_files = self._last_result.file_count
        total_size = format_file_size(self._last_result.total_size_bytes)
        parts = [f"{total_files} file{'s' if total_files != 1 else ''} ({total_size})"]

        if len(visible_files) != total_files:
            parts.append(f"showing {len(visible_files)}")
        if self._last_result.skipped_symlinks:
            count = self._last_result.skipped_symlinks
            parts.append(f"{count} link{'s' if count != 1 else ''} skipped")
        if self._last_result.cancelled:
            parts.append("partial scan")

        self.summary_label.setText(" · ".join(parts))

    def _set_table_rows(self, items: list[FileMetadata]) -> None:
        self._displayed_files = list(items)
        has_rows = bool(items)
        self.table.setRowCount(len(items))
        if not has_rows:
            self.extraction_panel.setVisible(False)
            self.extraction_panel.set_selected_file(None)

        if has_rows:
            self.table.setMinimumHeight(0)
            self.table.setMaximumHeight(16777215)
            self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.body_stack.setVisible(False)
            self._table_card_layout.setStretchFactor(self.table, 1)
            self._table_card_layout.setStretchFactor(self.body_stack, 0)
        else:
            self.table.setFixedHeight(36)
            self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.body_stack.setVisible(True)
            self._table_card_layout.setStretchFactor(self.table, 0)
            self._table_card_layout.setStretchFactor(self.body_stack, 1)

        for row, meta in enumerate(items):
            icon_name = _CATEGORY_ICONS.get(meta.category, "file")
            name_item = QTableWidgetItem(render_icon(icon_name, color="#52525B", size=15), meta.name)
            name_item.setToolTip(meta.path)

            type_item = QTableWidgetItem(meta.display_type)
            type_item.setToolTip(meta.extension or "No extension")

            size_item = QTableWidgetItem(meta.display_size)
            size_item.setData(Qt.ItemDataRole.UserRole, meta.size_bytes)
            size_item.setToolTip(f"{meta.size_bytes:,} bytes")

            modified_item = QTableWidgetItem(meta.display_modified)
            modified_item.setToolTip(meta.modified_at.isoformat(sep=" ", timespec="seconds"))

            location_item = QTableWidgetItem(meta.relative_location)
            location_item.setToolTip(meta.parent_dir)

            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, type_item)
            self.table.setItem(row, 2, size_item)
            self.table.setItem(row, 3, modified_item)
            self.table.setItem(row, 4, location_item)

    def _show_empty_state(
        self,
        icon_name: str,
        title: str,
        description: str,
        button_text: str,
        button_action: object,
    ) -> None:
        self.empty_state.title_label.setText(title)
        self.empty_state.description_label.setText(description)
        self.empty_action_button.setText(button_text)
        try:
            self.empty_action_button.clicked.disconnect()
        except RuntimeError:
            pass
        self.empty_action_button.clicked.connect(button_action)
        self.body_stack.setCurrentIndex(0)
        self.body_stack.setVisible(True)
