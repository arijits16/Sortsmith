"""Clean About dialog displaying Sortsmith identity, version, and local-first info."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.widgets.components import CardFrame, make_primary_button
from app.ui.widgets.icons import render_brand_pixmap
from app.utils.paths import APP_NAME, APP_TAGLINE, APP_VERSION


class AboutDialog(QDialog):
    """Lightweight light-themed About dialog for Sortsmith."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ConfirmDialog")
        self.setWindowTitle(f"About {APP_NAME}")
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon_label = QLabel(self)
        icon_label.setPixmap(render_brand_pixmap(size=42))
        icon_label.setFixedSize(42, 42)
        header.addWidget(icon_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel(f"{APP_NAME} v{APP_VERSION}", self)
        title.setObjectName("DialogTitle")
        tagline = QLabel(APP_TAGLINE, self)
        tagline.setObjectName("DialogSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(tagline)
        header.addLayout(title_col, 1)
        layout.addLayout(header)

        info_card = CardFrame(self)
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(16, 14, 16, 14)
        info_layout.setSpacing(8)

        body = QLabel(
            "Local AI-powered Windows desktop file manager and organization planner.\n\n"
            "• Read-only scanning, extraction (PDF, DOCX, TXT, CSV), and SHA-256 duplicates\n"
            "• Local-only Ollama inference (no external APIs; qwen2.5:3b default)\n"
            "• Explicit user approval before every move, with SQLite journal and undo\n\n"
            "Note: Ollama and its models must be installed separately to enable AI "
            "classification and natural-language organization planning.",
            info_card,
        )
        body.setObjectName("DialogBody")
        body.setWordWrap(True)
        info_layout.addWidget(body)
        layout.addWidget(info_card)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        close_btn = make_primary_button("Close", parent=self)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

