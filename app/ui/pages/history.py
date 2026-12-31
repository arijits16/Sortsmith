"""Activity History page displaying persisted SQLite operation records and undo."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.operation_record import (
    OperationRecord,
    OperationStatus,
    OperationType,
)
from app.ui.widgets.components import CardFrame, StatusBadge, make_secondary_button
from app.ui.widgets.empty_state import EmptyState
from app.ui.widgets.page_header import PageHeader


class ActivityHistoryPage(QWidget):
    """Persistent operation journal view displaying past moves, errors, and safe undo."""

    undo_requested = Signal(str)
    refresh_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._all_records: list[OperationRecord] = []
        self._visible_records: list[OperationRecord] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        header = PageHeader(
            "Activity History",
            "Review every verified file operation and safely undo supported movements.",
            self,
        )
        self.count_badge = StatusBadge("0 records", variant="neutral", parent=header)
        header.add_action(self.count_badge)

        self.operation_filter = QComboBox(header)
        self.operation_filter.setObjectName("FilterCombo")
        self.operation_filter.addItems(["All Operations", "Move", "Undo", "Failed"])
        self.operation_filter.currentTextChanged.connect(self._apply_filter)
        header.add_action(self.operation_filter)

        self.refresh_button = make_secondary_button("Refresh", parent=header)
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        header.add_action(self.refresh_button)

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
        self.table.itemSelectionChanged.connect(self._sync_undo_button)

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
            "Sortsmith keeps a persistent SQLite journal of every approved file movement. "
            "Executed operations and undo records will appear here.",
            self.body_stack,
        )
        self.body_stack.addWidget(empty)
        self.body_stack.addWidget(QWidget(self.body_stack))
        self.body_stack.setCurrentIndex(0)

        table_card_layout.addWidget(self.body_stack, 1)
        self._table_card_layout = table_card_layout

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(16, 10, 16, 10)
        footer_row.addStretch(1)

        self.undo_button = make_secondary_button("Undo Selected Move", "history", table_card)
        self.undo_button.setEnabled(False)
        self.undo_button.clicked.connect(self._on_undo_clicked)
        footer_row.addWidget(self.undo_button)
        table_card_layout.addLayout(footer_row)

        layout.addWidget(table_card, 1)

    def set_records(self, records: tuple[OperationRecord, ...] | list[OperationRecord]) -> None:
        """Populate the journal view from SQLite repository records."""
        self._all_records = list(records)
        self._apply_filter()

    def _apply_filter(self) -> None:
        selected = self.operation_filter.currentText()
        if selected == "Move":
            filtered = [r for r in self._all_records if r.operation_type is OperationType.MOVE]
        elif selected == "Undo":
            filtered = [r for r in self._all_records if r.operation_type is OperationType.UNDO]
        elif selected == "Failed":
            filtered = [
                r
                for r in self._all_records
                if r.status in (OperationStatus.FAILED, OperationStatus.NEEDS_RECOVERY)
            ]
        else:
            filtered = list(self._all_records)

        self._visible_records = filtered
        count = len(self._all_records)
        self.count_badge.setText(f"{count} record{'s' if count != 1 else ''}")

        has_rows = bool(filtered)
        self.table.setRowCount(len(filtered))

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

        for row, rec in enumerate(filtered):
            op_item = QTableWidgetItem(rec.operation_type.value)
            op_item.setToolTip(rec.operation_id)

            src_item = QTableWidgetItem(rec.source_path)
            src_item.setToolTip(rec.source_path)

            dest_item = QTableWidgetItem(rec.destination_path)
            dest_item.setToolTip(rec.destination_path)

            date_item = QTableWidgetItem(rec.started_at.replace("T", " "))
            status_item = QTableWidgetItem(rec.status.display_label)
            if rec.error_details:
                status_item.setToolTip(rec.error_details)

            self.table.setItem(row, 0, op_item)
            self.table.setItem(row, 1, src_item)
            self.table.setItem(row, 2, dest_item)
            self.table.setItem(row, 3, date_item)
            self.table.setItem(row, 4, status_item)

        self._sync_undo_button()

    def _sync_undo_button(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.undo_button.setEnabled(False)
            return
        idx = rows[0].row()
        if 0 <= idx < len(self._visible_records):
            rec = self._visible_records[idx]
            can_undo = (
                rec.operation_type is OperationType.MOVE
                and rec.status is OperationStatus.COMPLETED
            )
            self.undo_button.setEnabled(can_undo)
        else:
            self.undo_button.setEnabled(False)

    def _on_undo_clicked(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if 0 <= idx < len(self._visible_records):
            self.undo_requested.emit(self._visible_records[idx].operation_id)
