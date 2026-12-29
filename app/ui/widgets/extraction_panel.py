"""Compact document extraction preview panel for the File Explorer page."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from app.models.extraction_result import ExtractionResult, ExtractionStatus
from app.models.file_metadata import FileMetadata
from app.services.document_extractor import is_supported_extension
from app.ui.widgets.components import (
    CardFrame,
    SectionHeading,
    StatusBadge,
    make_primary_button,
    make_secondary_button,
)

_STATUS_BADGE_VARIANT: dict[ExtractionStatus, str] = {
    ExtractionStatus.SUCCESS: "success",
    ExtractionStatus.EMPTY: "warning",
    ExtractionStatus.UNSUPPORTED: "neutral",
    ExtractionStatus.FAILED: "warning",
    ExtractionStatus.TOO_LARGE: "warning",
}


class ExtractionPanel(CardFrame):
    """Displays selected-file extraction controls, metadata, status, and text preview."""

    extract_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_file: FileMetadata | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        # Header row
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(10)

        self.heading = SectionHeading(
            "Document Preview",
            "Select a supported file (PDF, DOCX, TXT, CSV) and click Extract Text",
            self,
        )
        top_row.addWidget(self.heading, 1)

        self.status_badge = StatusBadge("Idle", variant="neutral", parent=self)
        top_row.addWidget(self.status_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.extract_button = make_primary_button("Extract Text", "file", self)
        self.extract_button.setEnabled(False)
        self.extract_button.clicked.connect(self._on_extract_clicked)
        top_row.addWidget(self.extract_button)

        self.clear_button = make_secondary_button("Clear", parent=self)
        self.clear_button.setVisible(False)
        self.clear_button.clicked.connect(self.reset_preview)
        top_row.addWidget(self.clear_button)

        layout.addLayout(top_row)

        # Progress bar (shown only while extracting)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setObjectName("ScanProgress")
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(3)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        # Metrics / metadata line
        self.meta_label = QLabel("No file selected for extraction.", self)
        self.meta_label.setObjectName("MutedText")
        self.meta_label.setWordWrap(True)
        layout.addWidget(self.meta_label)

        # Read-only extracted text preview
        self.preview_text = QPlainTextEdit(self)
        self.preview_text.setObjectName("ExtractionPreview")
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText(
            "Extracted text will appear here after you click Extract Text. "
            "Content is read-only and never executed or sent externally."
        )
        self.preview_text.setMinimumHeight(96)
        self.preview_text.setMaximumHeight(175)
        layout.addWidget(self.preview_text)

    @property
    def current_file(self) -> FileMetadata | None:
        return self._current_file

    def set_selected_file(self, meta: FileMetadata | None, *, is_extracting: bool = False) -> None:
        """Update panel context when the user selects a row in the Explorer table."""
        self._current_file = meta
        self.preview_text.clear()
        self.clear_button.setVisible(False)
        self.progress_bar.setVisible(is_extracting)

        if meta is None:
            self.heading.title_label.setText("Document Preview")
            self.meta_label.setText("No file selected for extraction.")
            self.status_badge.setText("Idle")
            self.status_badge.set_variant("neutral")
            self.extract_button.setEnabled(False)
            return

        self.heading.title_label.setText(meta.name)
        supported = is_supported_extension(meta.extension)
        if supported:
            self.status_badge.setText(f"Supported · {meta.extension.lstrip('.').upper()}")
            self.status_badge.set_variant("info")
            self.meta_label.setText(
                f"{meta.display_size} · Click Extract Text to read document content."
            )
            self.extract_button.setEnabled(not is_extracting)
        else:
            self.status_badge.setText("Unsupported")
            self.status_badge.set_variant("neutral")
            ext_label = meta.extension or "(no extension)"
            self.meta_label.setText(
                f"Extraction supports PDF, DOCX, TXT, and CSV. Selected format: {ext_label}."
            )
            self.extract_button.setEnabled(False)

    def show_loading(self, file_path: str) -> None:
        """Display active extraction loading state."""
        self.progress_bar.setVisible(True)
        self.extract_button.setEnabled(False)
        self.status_badge.setText("Extracting...")
        self.status_badge.set_variant("info")
        self.meta_label.setText(f"Extracting text from {file_path}...")

    def show_result(self, result: ExtractionResult) -> None:
        """Render a completed `ExtractionResult` cleanly."""
        self.progress_bar.setVisible(False)
        self.clear_button.setVisible(True)
        self.status_badge.setText(result.display_status)
        self.status_badge.set_variant(_STATUS_BADGE_VARIANT.get(result.status, "neutral"))

        supported = is_supported_extension(result.extension)
        self.extract_button.setEnabled(supported)

        meta_parts = [
            f"{result.char_count:,} chars",
            f"{result.word_count:,} words",
        ]
        meta = result.metadata
        if "pages_processed" in meta:
            meta_parts.append(
                f"{meta['pages_processed']}/{meta.get('page_count', meta['pages_processed'])} pages"
            )
        if "encoding" in meta:
            meta_parts.append(f"encoding: {meta['encoding']}")
        if "delimiter" in meta:
            delim_map = {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe"}
            meta_parts.append(f"delimiter: {delim_map.get(meta['delimiter'], repr(meta['delimiter']))}")
        if "rows_processed" in meta:
            meta_parts.append(f"{meta['rows_processed']} rows")
        if meta.get("malformed_rows"):
            meta_parts.append(f"{meta['malformed_rows']} malformed row(s)")
        if result.is_truncated:
            reason = meta.get("truncation_reason", "limit")
            meta_parts.append(f"Truncated ({reason})")

        if result.error_message:
            meta_parts.append(result.error_message)

        self.meta_label.setText(" · ".join(meta_parts))
        if result.extracted_text:
            self.preview_text.setPlainText(result.extracted_text)
        else:
            self.preview_text.setPlainText(result.error_message or "No extractable text found.")

    def show_error(self, message: str) -> None:
        """Render an unexpected worker failure message."""
        self.progress_bar.setVisible(False)
        self.status_badge.setText("Failed")
        self.status_badge.set_variant("warning")
        self.meta_label.setText(message)
        self.preview_text.setPlainText(message)
        if self._current_file and is_supported_extension(self._current_file.extension):
            self.extract_button.setEnabled(True)

    def reset_preview(self) -> None:
        """Clear the preview text while keeping the selected file context."""
        self.set_selected_file(self._current_file)

    def _on_extract_clicked(self) -> None:
        if self._current_file is not None:
            self.extract_requested.emit(self._current_file.path)

