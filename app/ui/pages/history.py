"""Activity History page (Phase 1 UI foundation)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QStackedWidget,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.components import CardFrame, StatusBadge
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.page_header import PageHeader


class ActivityHistoryPage(QWidget):
    """Persistent operation journal view displaying past moves and undo records."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = PageHeader(
            "Activity History",
            "Review every verified file operation and safely undo supported movements.",
            self,
        )
        header.add_action(StatusBadge("0 records", variant="neutral", parent=header))

        self.operation_filter = QComboBox(header)
        self.operation_filter.setObjectName("FilterCombo")
        self.operation_filter.addItems(["All Operations", "Move", "Undo", "Failed"])
        header.add_action(self.operation_filter)
        layout.addWidget(header)

        table_card = CardFrame(self)
        table_card_layout = QVBoxLayout(table_card)
        table_card_layout.setContentsMargins(1, 1, 1, 1)
        table_card_layout.setSpacing(0)

        self.table = QTableWidget(0, 5, table_card)
        self.table.setObjectName("DataTable")
        self.table.setHorizontalHeaderLabels(
            ["Operation", "Source", "Destination", "Date", "Status"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        header_view = self.table.horizontalHeader()
        header_view.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setFixedHeight(36)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table_card_layout.addWidget(self.table)

        self.body_stack = QStackedWidget(table_card)
        empty = EmptyState(
            "history",
            "No operations recorded yet",
            "Sortsmith keeps a persistent journal of every approved file movement. "
            "Execution and safe undo will be implemented in Phase 7.",
            self.body_stack,
        )
        self.body_stack.addWidget(empty)
        self.body_stack.addWidget(QWidget(self.body_stack))
        self.body_stack.setCurrentIndex(0)

        table_card_layout.addWidget(self.body_stack, 1)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(16, 10, 16, 10)
        footer_row.addStretch(1)
        table_card_layout.addLayout(footer_row)

        layout.addWidget(table_card, 1)
