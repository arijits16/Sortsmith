"""Defensive, read-only document content extraction service.

Supported formats:
- PDF via PyMuPDF (`fitz`) — no OCR performed on image-only pages.
- DOCX via `python-docx` — paragraphs, tables in reading order, headers/footers.
- TXT via Python stdlib — deliberate decoding fallback with binary-content rejection.
- CSV via Python stdlib `csv` — delimiter sniffing, row cap, graceful malformed row handling.

Security note:
All extracted text must be treated as untrusted data by downstream AI components.
This service never executes macros/scripts, never follows external links, never
modifies source files, and never logs full extracted document contents.
"""

from __future__ import annotations

import csv
import io
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from app.models.extraction_result import (
    ExtractionLimits,
    ExtractionResult,
    ExtractionStatus,
)

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".docx", ".txt", ".csv"})

_TXT_BINARY_NULL_THRESHOLD = 0
_TXT_CONTROL_CHAR_RATIO_LIMIT = 0.15
_CSV_SNIFF_BYTES = 8192


def is_supported_extension(extension: str) -> bool:
    """Return True if `extension` is supported for content extraction."""
    normalized = extension.lower()
    if normalized and not normalized.startswith("."):
        normalized = f".{normalized}"
    return normalized in SUPPORTED_EXTENSIONS


def _count_words(text: str) -> int:
    if not text:
        return 0
    return len(text.split())


def _is_binary_like_bytes(raw: bytes) -> bool:
    """Detect probable binary files to avoid misinterpreting them as plain text."""
    if not raw:
        return False
    # Allow UTF-16/UTF-32 BOM-prefixed text files (which legitimately contain null bytes).
    if raw.startswith((b"\xff\xfe", b"\xfe\xff", b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return False
    if raw.count(b"\x00") > _TXT_BINARY_NULL_THRESHOLD:
        return True
    # Check ratio of disallowed ASCII control characters (excluding \t, \n, \r, \f, \v).
    allowed_ctrl = {9, 10, 11, 12, 13}
    sample = raw[:4096]
    ctrl_count = sum(1 for byte in sample if byte < 32 and byte not in allowed_ctrl)
    return (ctrl_count / len(sample)) > _TXT_CONTROL_CHAR_RATIO_LIMIT


def _has_excessive_control_chars(text: str) -> bool:
    if not text:
        return False
    sample = text[:4096]
    ctrl_count = sum(
        1 for ch in sample if ord(ch) < 32 and ch not in ("\t", "\n", "\r", "\f", "\v")
    )
    return (ctrl_count / len(sample)) > _TXT_CONTROL_CHAR_RATIO_LIMIT


def _decode_text_bytes(raw: bytes) -> tuple[str, str]:
    """Decode raw text bytes using a deliberate, documented fallback order.

    Strategy:
    1. Reject probable binary payloads (null bytes / excessive control characters).
    2. UTF-16 when a UTF-16 BOM is present.
    3. `utf-8-sig` (handles UTF-8 with or without BOM).
    4. `cp1252` (common Windows Western text encoding).
    5. `latin-1` (only if the decoded text passes the control-character check).
    """
    if _is_binary_like_bytes(raw):
        raise ValueError("File appears to contain binary or non-text content.")

    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
        return text, "utf-16"

    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if _has_excessive_control_chars(text):
            raise ValueError("File appears to contain binary or non-text content.")
        return text, encoding

    text = raw.decode("latin-1")
    if _has_excessive_control_chars(text):
        raise ValueError("File appears to contain binary or non-text content.")
    return text, "latin-1"


def _apply_char_limit(
    text: str,
    max_chars: int,
    metadata: dict[str, Any],
    *,
    reason: str = "max_extracted_chars",
) -> str:
    """Apply the documented truncation policy without silently discarding text."""
    if len(text) <= max_chars:
        metadata.setdefault("truncated", False)
        return text
    metadata["truncated"] = True
    metadata["truncation_reason"] = reason
    metadata["original_char_count"] = len(text)
    metadata["max_extracted_chars"] = max_chars
    return text[:max_chars]


class DocumentExtractor:
    """Read-only service that extracts structured text from PDF, DOCX, TXT, and CSV files."""

    def __init__(self, limits: ExtractionLimits | None = None) -> None:
        self.limits = limits or ExtractionLimits()

    def extract(self, file_path: str | Path) -> ExtractionResult:
        """Extract text from `file_path` without modifying the source file."""
        now = datetime.now()
        raw_path = str(file_path).strip()
        if not raw_path:
            return self._build_result(
                source_path="",
                extension="",
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message="No file path was provided.",
            )

        path = Path(raw_path)
        abs_path = str(path.resolve(strict=False))
        extension = path.suffix.lower()

        if not is_supported_extension(extension):
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.UNSUPPORTED,
                extracted_at=now,
                error_message=f"Unsupported file format: {extension or '(no extension)'}.",
                metadata={"supported_formats": sorted(SUPPORTED_EXTENSIONS)},
            )

        try:
            file_stat = os.stat(abs_path)
        except FileNotFoundError:
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message="Source file does not exist.",
            )
        except PermissionError:
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message="Permission denied while accessing the source file.",
            )
        except OSError as exc:
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message=f"Unable to access source file: {exc}",
            )

        if not path.is_file():
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message="Source path is not a regular file.",
            )

        if file_stat.st_size > self.limits.max_file_size_bytes:
            return self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.TOO_LARGE,
                extracted_at=now,
                error_message=(
                    f"File size ({file_stat.st_size:,} bytes) exceeds the configured limit "
                    f"({self.limits.max_file_size_bytes:,} bytes)."
                ),
                metadata={
                    "file_size_bytes": file_stat.st_size,
                    "max_file_size_bytes": self.limits.max_file_size_bytes,
                },
            )

        try:
            if extension == ".pdf":
                text, metadata = self._extract_pdf(abs_path)
            elif extension == ".docx":
                text, metadata = self._extract_docx(abs_path)
            elif extension == ".txt":
                text, metadata = self._extract_txt(abs_path)
            elif extension == ".csv":
                text, metadata = self._extract_csv(abs_path)
            else:
                return self._build_result(
                    source_path=abs_path,
                    extension=extension,
                    text="",
                    status=ExtractionStatus.UNSUPPORTED,
                    extracted_at=now,
                    error_message=f"Unsupported file format: {extension}.",
                )
        except PermissionError:
            result = self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message="Permission denied while reading the source file.",
            )
            self._log_outcome(result)
            return result
        except Exception as exc:
            result = self._build_result(
                source_path=abs_path,
                extension=extension,
                text="",
                status=ExtractionStatus.FAILED,
                extracted_at=now,
                error_message=str(exc) or type(exc).__name__,
            )
            self._log_outcome(result)
            return result

        metadata.setdefault("file_size_bytes", file_stat.st_size)
        metadata.setdefault("untrusted_content", True)
        status = ExtractionStatus.SUCCESS if text.strip() else ExtractionStatus.EMPTY
        error_msg = None
        if status is ExtractionStatus.EMPTY and extension == ".pdf" and metadata.get("has_images"):
            error_msg = (
                "No extractable text found. This PDF appears to contain images "
                "(OCR is not enabled in Phase 3)."
            )

        result = self._build_result(
            source_path=abs_path,
            extension=extension,
            text=text,
            status=status,
            extracted_at=now,
            error_message=error_msg,
            metadata=metadata,
        )
        self._log_outcome(result)
        return result

    def _extract_pdf(self, path: str) -> tuple[str, dict[str, Any]]:
        import pymupdf as fitz

        metadata: dict[str, Any] = {
            "ocr_performed": False,
            "page_count": 0,
            "pages_processed": 0,
            "pages_with_text": 0,
            "has_images": False,
            "truncated": False,
        }
        chunks: list[str] = []
        total_chars = 0
        max_chars = self.limits.max_extracted_chars
        max_pages = self.limits.max_pdf_pages

        with fitz.open(path) as doc:
            if doc.needs_pass:
                raise ValueError("PDF is encrypted and requires a password.")

            page_count = doc.page_count
            metadata["page_count"] = page_count

            for page_index in range(min(page_count, max_pages)):
                page = doc.load_page(page_index)
                if not metadata["has_images"] and page.get_images():
                    metadata["has_images"] = True

                page_text = (page.get_text("text") or "").strip()
                metadata["pages_processed"] = page_index + 1

                if not page_text:
                    continue

                metadata["pages_with_text"] += 1
                header = f"--- Page {page_index + 1} ---\n"
                chunk = f"{header}{page_text}"
                separator_len = 2 if chunks else 0

                if total_chars + separator_len + len(chunk) > max_chars:
                    remaining = max_chars - total_chars - separator_len
                    if remaining > 0:
                        chunks.append(chunk[:remaining])
                    metadata["truncated"] = True
                    metadata["truncation_reason"] = "max_extracted_chars"
                    metadata["max_extracted_chars"] = max_chars
                    break

                chunks.append(chunk)
                total_chars += separator_len + len(chunk)

            if page_count > max_pages and not metadata["truncated"]:
                metadata["truncated"] = True
                metadata["truncation_reason"] = "max_pdf_pages"
                metadata["max_pdf_pages"] = max_pages

        return "\n\n".join(chunks), metadata

    def _extract_docx(self, path: str) -> tuple[str, dict[str, Any]]:
        from docx import Document
        from docx.opc.exceptions import PackageNotFoundError
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        metadata: dict[str, Any] = {
            "paragraph_count": 0,
            "table_count": 0,
            "header_count": 0,
            "footer_count": 0,
            "truncated": False,
        }

        try:
            doc = Document(path)
        except (PackageNotFoundError, BadZipFile, ValueError, KeyError) as exc:
            raise ValueError(f"Invalid or corrupted DOCX file: {exc}") from exc

        sections_text: list[str] = []
        seen_headers: set[str] = set()
        seen_footers: set[str] = set()

        for section in doc.sections:
            header_lines = [p.text.strip() for p in section.header.paragraphs if p.text.strip()]
            header_block = "\n".join(header_lines)
            if header_block and header_block not in seen_headers:
                seen_headers.add(header_block)
                metadata["header_count"] += 1
                sections_text.append(f"[Header]\n{header_block}")

        # Walk body XML elements in document order so paragraphs and tables keep reading order.
        body_parent = doc.element.body
        for child in body_parent.iterchildren():
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                paragraph = Paragraph(child, doc)
                text = paragraph.text.strip()
                if text:
                    metadata["paragraph_count"] += 1
                    sections_text.append(text)
            elif tag == "tbl":
                table = Table(child, doc)
                metadata["table_count"] += 1
                rows_text: list[str] = []
                for row in table.rows:
                    cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
                    if any(cells):
                        rows_text.append(" | ".join(cells))
                if rows_text:
                    sections_text.append("\n".join(rows_text))

        for section in doc.sections:
            footer_lines = [p.text.strip() for p in section.footer.paragraphs if p.text.strip()]
            footer_block = "\n".join(footer_lines)
            if footer_block and footer_block not in seen_footers:
                seen_footers.add(footer_block)
                metadata["footer_count"] += 1
                sections_text.append(f"[Footer]\n{footer_block}")

        combined = "\n\n".join(sections_text)
        combined = _apply_char_limit(combined, self.limits.max_extracted_chars, metadata)
        return combined, metadata

    def _extract_txt(self, path: str) -> tuple[str, dict[str, Any]]:
        metadata: dict[str, Any] = {"truncated": False}
        with open(path, "rb") as handle:
            raw = handle.read(self.limits.max_file_size_bytes + 1)

        if len(raw) > self.limits.max_file_size_bytes:
            raise ValueError("File grew beyond configured size limit during read.")

        text, encoding = _decode_text_bytes(raw)
        metadata["encoding"] = encoding
        metadata["line_count"] = len(text.splitlines()) if text else 0
        text = _apply_char_limit(text, self.limits.max_extracted_chars, metadata)
        return text, metadata

    def _extract_csv(self, path: str) -> tuple[str, dict[str, Any]]:
        metadata: dict[str, Any] = {
            "rows_processed": 0,
            "malformed_rows": 0,
            "truncated": False,
        }

        with open(path, "rb") as handle:
            sample_bytes = handle.read(_CSV_SNIFF_BYTES)

        if _is_binary_like_bytes(sample_bytes):
            raise ValueError("CSV file appears to contain binary or non-text content.")

        encoding = "utf-8-sig"
        try:
            sample_text = sample_bytes.decode(encoding)
        except UnicodeDecodeError:
            encoding = "cp1252"
            sample_text = sample_bytes.decode(encoding, errors="strict")
        metadata["encoding"] = encoding

        delimiter = ","
        if sample_text.strip():
            try:
                dialect = csv.Sniffer().sniff(sample_text, delimiters=",;\t|")
                delimiter = dialect.delimiter
            except csv.Error:
                delimiter = ","
        metadata["delimiter"] = delimiter

        lines: list[str] = []
        total_chars = 0
        max_chars = self.limits.max_extracted_chars
        max_rows = self.limits.max_csv_rows

        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                reader = csv.reader(handle, delimiter=delimiter)
                header: list[str] | None = None
                while True:
                    try:
                        row = next(reader)
                    except StopIteration:
                        break
                    except csv.Error:
                        metadata["malformed_rows"] += 1
                        continue

                    if metadata["rows_processed"] >= max_rows:
                        metadata["truncated"] = True
                        metadata["truncation_reason"] = "max_csv_rows"
                        metadata["max_csv_rows"] = max_rows
                        break

                    cleaned = [cell.strip() for cell in row]
                    if not any(cleaned):
                        continue

                    if header is None:
                        header = cleaned
                        metadata["column_count"] = len(header)
                        formatted = "Columns: " + " | ".join(cleaned)
                    else:
                        if len(cleaned) != len(header):
                            metadata["malformed_rows"] += 1
                        formatted = " | ".join(cleaned)

                    sep_len = 1 if lines else 0
                    if total_chars + sep_len + len(formatted) > max_chars:
                        remaining = max_chars - total_chars - sep_len
                        if remaining > 0:
                            lines.append(formatted[:remaining])
                        metadata["truncated"] = True
                        metadata["truncation_reason"] = "max_extracted_chars"
                        metadata["max_extracted_chars"] = max_chars
                        break

                    lines.append(formatted)
                    total_chars += sep_len + len(formatted)
                    metadata["rows_processed"] += 1
        except UnicodeDecodeError as exc:
            raise ValueError(f"Failed to decode CSV file using {encoding}: {exc}") from exc

        return "\n".join(lines), metadata

    @staticmethod
    def _build_result(
        *,
        source_path: str,
        extension: str,
        text: str,
        status: ExtractionStatus,
        extracted_at: datetime,
        error_message: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ExtractionResult:
        return ExtractionResult(
            source_path=source_path,
            extension=extension,
            extracted_text=text,
            status=status,
            extracted_at=extracted_at,
            char_count=len(text),
            word_count=_count_words(text),
            error_message=error_message,
            metadata=metadata or {},
        )

    @staticmethod
    def _log_outcome(result: ExtractionResult) -> None:
        # Never log full extracted document contents.
        if result.status is ExtractionStatus.FAILED:
            logger.warning(
                "Extraction failed for %s (%s): %s",
                result.source_path,
                result.extension,
                result.error_message,
            )
        else:
            logger.info(
                "Extraction finished for %s (%s): status=%s chars=%d words=%d truncated=%s",
                result.source_path,
                result.extension,
                result.status.value,
                result.char_count,
                result.word_count,
                result.is_truncated,
            )
