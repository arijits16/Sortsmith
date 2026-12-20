"""File Explorer page (Phase 1 UI foundation)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.components import (
    CardFrame,
    SearchInput,
    make_primary_button,
)
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.page_header import PageHeader


class FileExplorerPage(QWidget):
    """Structured file browser interface with search, filters, and table view."""

    select_folder_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = PageHeader(
            "File Explorer",
            "Inspect scanned files, metadata, and detected categories inside your selected folder.",
            self,
        )
        self.select_folder_button = make_primary_button("Select Folder", "folder", header)
        self.select_folder_button.clicked.connect(self.select_folder_requested.emit)
        header.add_action(self.select_folder_button)
        layout.addWidget(header)

        # Toolbar card: folder path + search + filters
        toolbar_card = CardFrame(self)
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(16, 14, 16, 14)
        toolbar_layout.setSpacing(10)

        self.folder_path_input = QLineEdit(toolbar_card)
        self.folder_path_input.setObjectName("FolderPathInput")
        self.folder_path_input.setReadOnly(True)
        self.folder_path_input.setPlaceholderText("No folder selected (folder scanning begins in Phase 2)")
        toolbar_layout.addWidget(self.folder_path_input)

        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(10)

        self.search_input = SearchInput("Search by filename or extension...", toolbar_card)
        filter_row.addWidget(self.search_input, 1)

        self.category_filter = QComboBox(toolbar_card)
        self.category_filter.setObjectName("FilterCombo")
        self.category_filter.addItems(
            ["All Categories", "Documents", "Images", "Videos", "Code", "Archives", "Other"]
        )
        filter_row.addWidget(self.category_filter)

        self.type_filter = QComboBox(toolbar_card)
        self.type_filter.setObjectName("FilterCombo")
        self.type_filter.addItems(
            ["All Types", "PDF", "DOCX", "TXT / CSV", "Images", "Videos", "Archives"]
        )
        filter_row.addWidget(self.type_filter)

        toolbar_layout.addLayout(filter_row)
        layout.addWidget(toolbar_card)

        # Table card with empty state overlay
        table_card = CardFrame(self)
        table_card_layout = QVBoxLayout(table_card)
        table_card_layout.setContentsMargins(1, 1, 1, 1)
        table_card_layout.setSpacing(0)

        self.table = QTableWidget(0, 4, table_card)
        self.table.setObjectName("DataTable")
        self.table.setHorizontalHeaderLabels(["Name", "Type", "Size", "Last Modified"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        header_view = self.table.horizontalHeader()
        header_view.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setFixedHeight(36)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table_card_layout.addWidget(self.table)

        self.body_stack = QStackedWidget(table_card)
        empty = EmptyState(
            "folder",
            "No folder selected",
            "Choose a local directory to browse its files, inspect metadata, and filter by category. "
            "Recursive scanning will be enabled in Phase 2.",
            self.body_stack,
        )
        empty_btn = make_primary_button("Select Folder", "folder", empty)
        empty_btn.clicked.connect(self.select_folder_requested.emit)
        empty.add_action(empty_btn)

        self.body_stack.addWidget(empty)
        self.body_stack.addWidget(QWidget(self.body_stack))
        self.body_stack.setCurrentIndex(0)

        table_card_layout.addWidget(self.body_stack, 1)
        layout.addWidget(table_card, 1)
