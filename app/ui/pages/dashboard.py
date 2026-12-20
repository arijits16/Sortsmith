"""Dashboard overview page (Phase 1 UI foundation)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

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
    """Primary landing page displaying workspace status, summaries, and quick actions."""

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
        header.add_action(StatusBadge("No folder selected", variant="neutral", parent=header))
        layout.addWidget(header)

        # Workspace selection card
        workspace_card = self._build_workspace_card(content)
        layout.addWidget(workspace_card)

        # Statistics row (4 cards — strictly empty/placeholder values)
        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setHorizontalSpacing(14)
        stats_grid.setVerticalSpacing(14)

        cards = [
            StatCard("Total Files", "—", "Select a folder to scan", "file", content),
            StatCard("Total Size", "—", "Calculated after scanning", "hard-drive", content),
            StatCard("Duplicates Found", "—", "Exact SHA-256 detection", "copy", content),
            StatCard("Organized Files", "—", "Updates after approved runs", "check-circle", content),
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
        path_label = QLabel("No folder selected yet — choose a directory to begin organizing.", card)
        path_label.setObjectName("WorkspacePathText")
        path_label.setWordWrap(True)

        text_col.addWidget(heading)
        text_col.addWidget(path_label)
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
        top_row.addWidget(
            SectionHeading(
                "Organized Files Overview",
                "Default MVP categories awaiting first scan",
                card,
            ),
            1,
        )
        top_row.addWidget(StatusBadge("6 categories", variant="neutral", parent=card))
        layout.addLayout(top_row)

        rows_container = QVBoxLayout()
        rows_container.setContentsMargins(0, 0, 0, 0)
        rows_container.setSpacing(0)

        for idx, (name, icon_name, desc) in enumerate(_CATEGORY_SPECS):
            row_frame = QFrame(card)
            row_frame.setObjectName("CategoryRow")
            if idx == len(_CATEGORY_SPECS) - 1:
                row_frame.setProperty("last", "true")

            row = QHBoxLayout(row_frame)
            row.setContentsMargins(2, 6, 2, 6)
            row.setSpacing(10)

            row.addWidget(
                make_icon_chip(icon_name, color="#52525B", chip_size=28, icon_size=14, parent=row_frame)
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

        empty = EmptyState(
            "history",
            "No activity recorded yet",
            "Once you scan a folder and approve an organization plan, every verified move and undo action will appear here.",
            card,
        )
        explorer_btn = make_secondary_button("Open Explorer", "folder", empty)
        explorer_btn.clicked.connect(lambda: self.navigate_requested.emit("explorer"))
        organizer_btn = make_primary_button("Open AI Organizer", "sparkles", empty)
        organizer_btn.clicked.connect(lambda: self.navigate_requested.emit("organizer"))
        empty.add_action(explorer_btn)
        empty.add_action(organizer_btn)

        layout.addWidget(empty, 1)
        return card
