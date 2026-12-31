"""Dashboard overview page connected to live Sortsmith application state."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QVBoxLayout,
    QWidget,
)

from app.models.file_metadata import format_file_size
from app.models.operation_record import OperationRecord
from app.ui.widgets.components import (
    CardFrame,
    SectionHeading,
    StatusBadge,
    make_icon_chip,
    make_primary_button,
    make_secondary_button,
)
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.page_header import PageHeader
from app.ui.widgets.stat_card import StatCard

_CATEGORY_SPECS: tuple[tuple[str, str, str], ...] = (
    ("Documents", "file", "PDF, DOCX, TXT, CSV, spreadsheets"),
    ("Images", "image", "PNG, JPG, WebP, SVG, screenshots"),
    ("Videos", "video", "MP4, MKV, MOV, recordings"),
    ("Code", "code", "Source files, scripts, notebooks"),
    ("Archives", "archive", "ZIP, 7Z, RAR, compressed backups"),
    ("Other", "box", "Uncategorized or custom extensions"),
)


class DashboardPage(QScrollArea):
    """Primary landing page displaying live workspace status, summaries, and recent activity."""

    navigate_requested = Signal(str)
    select_folder_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PageScrollArea")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget(self)
        content.setObjectName("PageScrollContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 20, 28, 20)
        layout.setSpacing(14)

        # Welcome header
        header = PageHeader(
            "Welcome to Sortsmith",
            "Scan local folders, review duplicates, and organize files with transparent AI-assisted plans.",
            content,
        )
        self.workspace_badge = StatusBadge("No folder selected", variant="neutral", parent=header)
        header.add_action(self.workspace_badge)
        layout.addWidget(header)

        # Workspace selection card
        workspace_card = self._build_workspace_card(content)
        layout.addWidget(workspace_card)

        # Statistics row (live-updated; defaults to honest "—" placeholders)
        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setHorizontalSpacing(14)
        stats_grid.setVerticalSpacing(14)

        self.total_files_card = StatCard(
            "Total Files", "—", "Select a folder to scan", "file", content
        )
        self.total_size_card = StatCard(
            "Total Size", "—", "Calculated after scanning", "hard-drive", content
        )
        self.duplicates_card = StatCard(
            "Duplicates Found", "—", "Exact SHA-256 detection", "copy", content
        )
        self.organized_card = StatCard(
            "Organized Files", "—", "Updates after approved runs", "check-circle", content
        )
        cards = [
            self.total_files_card,
            self.total_size_card,
            self.duplicates_card,
            self.organized_card,
        ]
        for col, card in enumerate(cards):
            stats_grid.addWidget(card, 0, col)
            stats_grid.setColumnStretch(col, 1)
        layout.addLayout(stats_grid)

        # Lower two-column overview
        lower_row = QHBoxLayout()
        lower_row.setContentsMargins(0, 0, 0, 0)
        lower_row.setSpacing(16)

        lower_row.addWidget(self._build_categories_card(content), 5)
        lower_row.addWidget(self._build_recent_activity_card(content), 6)
        layout.addLayout(lower_row)

        layout.addStretch(1)
        self.setWidget(content)

    def _build_workspace_card(self, parent: QWidget) -> CardFrame:
        card = CardFrame(parent)
        row = QHBoxLayout(card)
        row.setContentsMargins(20, 18, 20, 18)
        row.setSpacing(16)

        row.addWidget(
            make_icon_chip(
                "folder",
                color="#3B5BDB",
                chip_size=42,
                icon_size=20,
                accent=True,
                parent=card,
            )
        )

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(3)

        heading = SectionHeading("Workspace Folder", parent=card)
        self.workspace_path_label = QLabel(
            "No folder selected yet — choose a directory to begin organizing.", card
        )
        self.workspace_path_label.setObjectName("WorkspacePathText")
        self.workspace_path_label.setWordWrap(True)

        self.last_scan_label = QLabel("Last scan: Not scanned yet", card)
        self.last_scan_label.setObjectName("MutedText")

        text_col.addWidget(heading)
        text_col.addWidget(self.workspace_path_label)
        text_col.addWidget(self.last_scan_label)
        row.addLayout(text_col, 1)

        self.select_folder_button = make_primary_button("Select Folder", "folder", card)
        self.select_folder_button.clicked.connect(self.select_folder_requested.emit)
        row.addWidget(self.select_folder_button)
        return card

    def _build_categories_card(self, parent: QWidget) -> CardFrame:
        card = CardFrame(parent)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        self.categories_heading = SectionHeading(
            "Scanned Files Overview",
            "Default MVP categories awaiting first scan",
            card,
        )
        top_row.addWidget(self.categories_heading, 1)
        top_row.addWidget(StatusBadge("6 categories", variant="neutral", parent=card))
        layout.addLayout(top_row)

        rows_container = QVBoxLayout()
        rows_container.setContentsMargins(0, 0, 0, 0)
        rows_container.setSpacing(0)

        self._category_count_labels: dict[str, QLabel] = {}
        for idx, (name, icon_name, desc) in enumerate(_CATEGORY_SPECS):
            row_frame = QFrame(card)
            row_frame.setObjectName("CategoryRow")
            if idx == len(_CATEGORY_SPECS) - 1:
                row_frame.setProperty("last", "true")

            row = QHBoxLayout(row_frame)
            row.setContentsMargins(2, 6, 2, 6)
            row.setSpacing(10)

            row.addWidget(
                make_icon_chip(
                    icon_name, color="#52525B", chip_size=28, icon_size=14, parent=row_frame
                )
            )

            label_col = QVBoxLayout()
            label_col.setContentsMargins(0, 0, 0, 0)
            label_col.setSpacing(1)
            cat_name = QLabel(name, row_frame)
            cat_name.setObjectName("CategoryName")
            cat_desc = QLabel(desc, row_frame)
            cat_desc.setObjectName("MutedText")
            label_col.addWidget(cat_name)
            label_col.addWidget(cat_desc)
            row.addLayout(label_col, 1)

            count = QLabel("—", row_frame)
            count.setObjectName("CategoryCount")
            self._category_count_labels[name] = count
            row.addWidget(count)
            rows_container.addWidget(row_frame)

        layout.addLayout(rows_container)
        return card

    def _build_recent_activity_card(self, parent: QWidget) -> CardFrame:
        card = CardFrame(parent)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.addWidget(
            SectionHeading(
                "Recent Activity",
                "Approved file movements and undo events",
                card,
            ),
            1,
        )
        view_all_btn = make_secondary_button("View History", parent=card)
        view_all_btn.clicked.connect(lambda: self.navigate_requested.emit("history"))
        top_row.addWidget(view_all_btn)
        layout.addLayout(top_row)

        self.activity_stack = QStackedWidget(card)

        empty = EmptyState(
            "history",
            "No activity recorded yet",
            "Once you scan a folder and approve an organization plan, every verified move and undo action will appear here.",
            self.activity_stack,
        )
        explorer_btn = make_secondary_button("Open Explorer", "folder", empty)
        explorer_btn.clicked.connect(lambda: self.navigate_requested.emit("explorer"))
        organizer_btn = make_primary_button("Open AI Organizer", "sparkles", empty)
        organizer_btn.clicked.connect(lambda: self.navigate_requested.emit("organizer"))
        empty.add_action(explorer_btn)
        empty.add_action(organizer_btn)
        self.activity_stack.addWidget(empty)

        self.activity_table = QTableWidget(0, 3, self.activity_stack)
        self.activity_table.setObjectName("DataTable")
        self.activity_table.setHorizontalHeaderLabels(["Operation", "File", "Status"])
        self.activity_table.verticalHeader().setVisible(False)
        self.activity_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.activity_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.activity_table.setShowGrid(False)
        self.activity_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header = self.activity_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.activity_stack.addWidget(self.activity_table)

        self.activity_stack.setCurrentIndex(0)
        layout.addWidget(self.activity_stack, 1)
        return card

    # --- Live data update slots ---

    def set_workspace(self, folder_path: str, last_scan_text: str = "") -> None:
        if not folder_path:
            self.workspace_path_label.setText(
                "No folder selected yet — choose a directory to begin organizing."
            )
            self.workspace_badge.setText("No folder selected")
            self.workspace_badge.set_variant("neutral")
            self.last_scan_label.setText("Last scan: Not scanned yet")
            return

        folder_name = Path(folder_path).name or folder_path
        self.workspace_path_label.setText(folder_path)
        self.workspace_path_label.setToolTip(folder_path)
        self.workspace_badge.setText(folder_name)
        self.workspace_badge.set_variant("info")
        if last_scan_text:
            self.last_scan_label.setText(f"Last scan: {last_scan_text}")

    def update_scan_stats(
        self,
        *,
        file_count: int,
        total_size_bytes: int,
        supported_doc_count: int,
        category_counts: dict[str, int],
        last_scan_text: str,
    ) -> None:
        self.total_files_card.value_label.setText(f"{file_count:,}")
        self.total_files_card.caption_label.setText(
            f"{supported_doc_count:,} supported doc{'s' if supported_doc_count != 1 else ''} (PDF/DOCX/TXT/CSV)"
        )
        self.total_size_card.value_label.setText(format_file_size(total_size_bytes))
        self.total_size_card.caption_label.setText("Across current scan")
        self.last_scan_label.setText(f"Last scan: {last_scan_text}")
        if self.categories_heading.subtitle_label is not None:
            self.categories_heading.subtitle_label.setText("Counts from latest scan")

        # Collapse sub-categories cleanly into the 6 dashboard overview rows.
        mapped = {
            "Documents": (
                category_counts.get("Documents", 0)
                + category_counts.get("Spreadsheets", 0)
                + category_counts.get("Presentations", 0)
            ),
            "Images": category_counts.get("Images", 0),
            "Videos": category_counts.get("Videos", 0),
            "Code": category_counts.get("Code", 0),
            "Archives": category_counts.get("Archives", 0),
            "Other": category_counts.get("Other", 0) + category_counts.get("Audio", 0),
        }
        for name, label in self._category_count_labels.items():
            label.setText(f"{mapped.get(name, 0):,}")

    def update_duplicate_stats(self, group_count: int, extra_copies: int) -> None:
        self.duplicates_card.value_label.setText(f"{group_count:,}")
        self.duplicates_card.caption_label.setText(
            f"{extra_copies:,} extra cop{'y' if extra_copies == 1 else 'ies'} detected"
        )

    def update_classification_caption(self, classified: int, total: int) -> None:
        self.total_files_card.caption_label.setText(
            f"{classified:,}/{total:,} classified via local AI"
        )

    def update_organized_count(self, completed_moves: int) -> None:
        self.organized_card.value_label.setText(f"{completed_moves:,}")
        self.organized_card.caption_label.setText("Completed moves in journal")

    def update_recent_activity(self, records: tuple[OperationRecord, ...] | list[OperationRecord]) -> None:
        recent = list(records)[:6]
        if not recent:
            self.activity_table.setRowCount(0)
            self.activity_stack.setCurrentIndex(0)
            return

        self.activity_table.setRowCount(len(recent))
        for row, rec in enumerate(recent):
            op_item = QTableWidgetItem(rec.operation_type.value)
            file_item = QTableWidgetItem(Path(rec.source_path).name)
            file_item.setToolTip(f"{rec.source_path} → {rec.destination_path}")
            status_item = QTableWidgetItem(rec.status.display_label)
            if rec.error_details:
                status_item.setToolTip(rec.error_details)
            self.activity_table.setItem(row, 0, op_item)
            self.activity_table.setItem(row, 1, file_item)
            self.activity_table.setItem(row, 2, status_item)

        self.activity_stack.setCurrentIndex(1)
