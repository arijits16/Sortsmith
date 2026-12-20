"""Reusable UI primitives shared across Sortsmith pages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets.icons import render_pixmap


class CardFrame(QFrame):
    """Standard white bordered surface container."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setFrameShape(QFrame.Shape.StyledPanel)


class SectionHeading(QWidget):
    """Compact section heading with optional trailing helper label."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("SectionHeading")
        layout.addWidget(self.title_label)

        if subtitle:
            self.subtitle_label = QLabel(subtitle, self)
            self.subtitle_label.setObjectName("SectionSubtext")
            self.subtitle_label.setWordWrap(True)
            layout.addWidget(self.subtitle_label)
        else:
            self.subtitle_label = None


class StatusBadge(QLabel):
    """Subtle rounded status pill."""

    _OBJECT_NAMES = {
        "neutral": "BadgeNeutral",
        "info": "BadgeInfo",
        "success": "BadgeSuccess",
        "warning": "BadgeWarning",
    }

    def __init__(
        self,
        text: str,
        variant: str = "neutral",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self.set_variant(variant)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_variant(self, variant: str) -> None:
        self.setObjectName(self._OBJECT_NAMES.get(variant, "BadgeNeutral"))
        self.style().unpolish(self)
        self.style().polish(self)


class SearchInput(QLineEdit):
    """Styled search input with a leading magnifying-glass icon."""

    def __init__(
        self,
        placeholder: str = "Search files...",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SearchInput")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.addAction(
            render_pixmap("search", color="#71717A", size=16),
            QLineEdit.ActionPosition.LeadingPosition,
        )


def make_primary_button(
    text: str,
    icon_name: str | None = None,
    parent: QWidget | None = None,
) -> QPushButton:
    """Create a primary indigo action button."""
    button = QPushButton(text, parent)
    button.setObjectName("PrimaryButton")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        button.setIcon(render_pixmap(icon_name, color="#FFFFFF", size=15))
    return button


def make_secondary_button(
    text: str,
    icon_name: str | None = None,
    parent: QWidget | None = None,
) -> QPushButton:
    """Create a neutral bordered secondary button."""
    button = QPushButton(text, parent)
    button.setObjectName("SecondaryButton")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        button.setIcon(render_pixmap(icon_name, color="#3F3F46", size=15))
    return button


def make_icon_chip(
    icon_name: str,
    *,
    color: str = "#52525B",
    chip_size: int = 34,
    icon_size: int = 17,
    accent: bool = False,
    parent: QWidget | None = None,
) -> QFrame:
    """Create a small rounded container holding a centered vector icon."""
    chip = QFrame(parent)
    chip.setObjectName("IconChipAccent" if accent else "IconChip")
    chip.setFixedSize(chip_size, chip_size)

    layout = QHBoxLayout(chip)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    label = QLabel(chip)
    label.setPixmap(render_pixmap(icon_name, color=color, size=icon_size))
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(label)
    return chip
