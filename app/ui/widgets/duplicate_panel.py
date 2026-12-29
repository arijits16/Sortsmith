"""Read-only duplicate groups panel embedded inside the File Explorer page."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models.duplicate_group import DuplicateDetectionStatus, DuplicateScanResult
from app.models.file_metadata import format_file_size
from app.ui.widgets.components import (
    CardFrame,
    SectionHeading,
    StatusBadge,
    make_secondary_button,
)
from app.ui.widgets.icons import render_icon


class DuplicatePanel(CardFrame):
    """Displays SHA-256 exact duplicate groups clearly separated from normal files."""

    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(10)

        self.heading = SectionHeading(
            "Exact Duplicate Groups",
            "Read-only SHA-256 verification — no files are automatically selected or deleted.",
            self,
        )
        top_row.addWidget(self.heading, 1)

        self.summary_badge = StatusBadge("0 groups", variant="neutral", parent=self)
        top_row.addWidget(self.summary_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.close_button = make_secondary_button("Hide", parent=self)
        self.close_button.clicked.connect(self.close_requested.emit)
        top_row.addWidget(self.close_button)

        layout.addLayout(top_row)

        self.summary_label = QLabel("Run Find Duplicates to compare matching-size files.", self)
        self.summary_label.setObjectName("MutedText")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.tree = QTreeWidget(self)
        self.tree.setObjectName("DuplicateTree")
        self.tree.setHeaderLabels(["Group / File", "Location", "Size", "SHA-256"])
        self.tree.setAlternatingRowColors(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.tree.setMinimumHeight(140)
        self.tree.setMaximumHeight(230)

        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.tree)

    def show_result(self, result: DuplicateScanResult) -> None:
        """Populate the tree with verified duplicate groups."""
        self.tree.clear()

        if result.group_count == 0:
            self.summary_badge.setText("0 groups")
            self.summary_badge.set_variant("success")
            status_note = (
                "Scan cancelled early. "
                if result.status is DuplicateDetectionStatus.CANCELLED
                else ""
            )
            self.summary_label.setText(
                f"{status_note}No exact duplicates found across {result.files_considered} file(s) "
                f"({result.files_hashed} hashed)."
            )
            return

        wasted = format_file_size(result.total_duplicated_bytes)
        self.summary_badge.setText(
            f"{result.group_count} group{'s' if result.group_count != 1 else ''}"
        )
        self.summary_badge.set_variant("warning")

        parts = [
            f"{result.total_duplicate_files} matching files ({result.total_extra_copies} extra cop{'y' if result.total_extra_copies == 1 else 'ies'})",
            f"{wasted} potential duplicated storage",
            f"{result.files_hashed} hashed",
        ]
        if result.errors:
            parts.append(f"{len(result.errors)} error(s)")
        if result.status is DuplicateDetectionStatus.CANCELLED:
            parts.append("partial scan")
        self.summary_label.setText(" · ".join(parts))

        copy_icon = render_icon("copy", color="#B45309", size=14)
        file_icon = render_icon("file", color="#52525B", size=14)

        for idx, group in enumerate(result.groups, start=1):
            group_item = QTreeWidgetItem(
                [
                    f"Group {idx} ({group.copy_count} copies)",
                    f"{group.display_duplicated_size} duplicated",
                    group.display_size,
                    group.short_hash,
                ]
            )
            group_item.setIcon(0, copy_icon)
            group_item.setToolTip(3, group.sha256)
            font = group_item.font(0)
            font.setBold(True)
            group_item.setFont(0, font)

            for dup_file in group.files:
                child = QTreeWidgetItem(
                    [
                        dup_file.name,
                        dup_file.relative_location,
                        dup_file.display_size,
                        dup_file.sha256[:12],
                    ]
                )
                child.setIcon(0, file_icon)
                child.setToolTip(0, dup_file.path)
                child.setToolTip(1, dup_file.path)
                child.setToolTip(3, dup_file.sha256)
                group_item.addChild(child)

            self.tree.addTopLevelItem(group_item)
            group_item.setExpanded(True)
