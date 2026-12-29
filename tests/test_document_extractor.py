"""Automated tests for Phase 3 document content extraction and Explorer integration."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf as fitz
import pytest
from docx import Document
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from app.models.extraction_result import ExtractionLimits, ExtractionStatus
from app.services.document_extractor import DocumentExtractor, is_supported_extension
from app.ui.main_window import MainWindow, load_stylesheet


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyleSheet(load_stylesheet())
    return app


def _make_pdf(path: Path, pages: list[str], *, encrypt_password: str | None = None) -> None:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    if encrypt_password:
        doc.save(
            str(path),
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        doc.save(str(path))
    doc.close()


def _make_image_only_pdf(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page()
    # Create a tiny solid RGB pixmap and embed it without any text layer.
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 20, 20), 0)
    pix.clear_with(180)
    page.insert_image(fitz.Rect(72, 72, 172, 172), pixmap=pix)
    doc.save(str(path))
    doc.close()


def _make_docx(
    path: Path,
    *,
    paragraphs: list[str] = (),
    table_rows: list[list[str]] = (),
    header: str | None = None,
    footer: str | None = None,
) -> None:
    doc = Document()
    if header:
        doc.sections[0].header.paragraphs[0].text = header
    if footer:
        doc.sections[0].footer.paragraphs[0].text = footer
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_rows:
        table = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, val in enumerate(row):
                table.cell(r_idx, c_idx).text = val
    doc.save(str(path))


# --- General & Safeguards ---


@pytest.mark.parametrize(
    ("ext", "expected"),
    [
        (".pdf", True),
        (".PDF", True),
        ("docx", True),
        (".txt", True),
        (".csv", True),
        (".png", False),
        (".exe", False),
        ("", False),
    ],
)
def test_is_supported_extension(ext: str, expected: bool) -> None:
    assert is_supported_extension(ext) is expected


def test_unsupported_missing_and_permission_errors(tmp_path: Path) -> None:
    extractor = DocumentExtractor()

    img = tmp_path / "photo.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    res_unsup = extractor.extract(img)
    assert res_unsup.status is ExtractionStatus.UNSUPPORTED
    assert res_unsup.extracted_text == ""

    missing = tmp_path / "missing.txt"
    res_missing = extractor.extract(missing)
    assert res_missing.status is ExtractionStatus.FAILED
    assert "does not exist" in (res_missing.error_message or "").lower()

    denied = tmp_path / "denied.txt"
    denied.write_text("secret", encoding="utf-8")
    with patch("app.services.document_extractor.os.stat", side_effect=PermissionError("denied")):
        res_perm = extractor.extract(denied)
    assert res_perm.status is ExtractionStatus.FAILED
    assert "permission" in (res_perm.error_message or "").lower()


def test_too_large_and_truncation_metadata(tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    big.write_text("a" * 500, encoding="utf-8")

    strict_size = DocumentExtractor(ExtractionLimits(max_file_size_bytes=100))
    res_large = strict_size.extract(big)
    assert res_large.status is ExtractionStatus.TOO_LARGE
    assert res_large.metadata["file_size_bytes"] == 500

    strict_chars = DocumentExtractor(ExtractionLimits(max_extracted_chars=50))
    res_trunc = strict_chars.extract(big)
    assert res_trunc.status is ExtractionStatus.SUCCESS
    assert res_trunc.is_truncated is True
    assert res_trunc.char_count == 50
    assert res_trunc.metadata["original_char_count"] == 500
    assert res_trunc.metadata["truncation_reason"] == "max_extracted_chars"


# --- PDF ---


def test_pdf_single_multipage_empty_scanned_corrupted_encrypted(tmp_path: Path) -> None:
    extractor = DocumentExtractor()

    single = tmp_path / "single.pdf"
    _make_pdf(single, ["Sortsmith phase three PDF test"])
    res_single = extractor.extract(single)
    assert res_single.status is ExtractionStatus.SUCCESS
    assert "Sortsmith phase three PDF test" in res_single.extracted_text
    assert res_single.metadata["page_count"] == 1
    assert res_single.metadata["pages_processed"] == 1
    assert res_single.word_count >= 5

    multi = tmp_path / "multi.pdf"
    _make_pdf(multi, ["First page text", "", "Third page text"])
    res_multi = extractor.extract(multi)
    assert res_multi.status is ExtractionStatus.SUCCESS
    assert "--- Page 1 ---" in res_multi.extracted_text
    assert "--- Page 3 ---" in res_multi.extracted_text
    assert res_multi.metadata["page_count"] == 3
    assert res_multi.metadata["pages_with_text"] == 2

    empty = tmp_path / "empty.pdf"
    _make_pdf(empty, [""])
    res_empty = extractor.extract(empty)
    assert res_empty.status is ExtractionStatus.EMPTY
    assert res_empty.extracted_text == ""
    assert res_empty.metadata["ocr_performed"] is False

    scanned = tmp_path / "scanned.pdf"
    _make_image_only_pdf(scanned)
    res_scanned = extractor.extract(scanned)
    assert res_scanned.status is ExtractionStatus.EMPTY
    assert res_scanned.metadata["has_images"] is True
    assert res_scanned.metadata["ocr_performed"] is False
    assert "OCR" in (res_scanned.error_message or "")

    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"not a valid pdf header %garbage%")
    res_corrupt = extractor.extract(corrupt)
    assert res_corrupt.status is ExtractionStatus.FAILED

    encrypted = tmp_path / "encrypted.pdf"
    _make_pdf(encrypted, ["Secret content"], encrypt_password="password123")
    res_enc = extractor.extract(encrypted)
    assert res_enc.status is ExtractionStatus.FAILED
    assert "encrypted" in (res_enc.error_message or "").lower()

    # Exceeds size limit
    res_size = DocumentExtractor(ExtractionLimits(max_file_size_bytes=10)).extract(single)
    assert res_size.status is ExtractionStatus.TOO_LARGE


# --- DOCX ---


def test_docx_paragraphs_tables_headers_footers_empty_and_corrupt(tmp_path: Path) -> None:
    extractor = DocumentExtractor()

    full = tmp_path / "full.docx"
    _make_docx(
        full,
        paragraphs=["Intro paragraph", "Second paragraph"],
        table_rows=[["Item", "Cost"], ["Laptop", "1200"]],
        header="Sortsmith Report Header",
        footer="Confidential Footer",
    )
    res = extractor.extract(full)
    assert res.status is ExtractionStatus.SUCCESS
    assert "[Header]" in res.extracted_text
    assert "Sortsmith Report Header" in res.extracted_text
    assert "Intro paragraph" in res.extracted_text
    assert "Item | Cost" in res.extracted_text
    assert "Laptop | 1200" in res.extracted_text
    assert "[Footer]" in res.extracted_text
    assert "Confidential Footer" in res.extracted_text
    assert res.metadata["paragraph_count"] == 2
    assert res.metadata["table_count"] == 1
    assert res.metadata["header_count"] == 1
    assert res.metadata["footer_count"] == 1

    # Verify reading order: header -> intro -> table -> footer
    assert (
        res.extracted_text.index("Intro paragraph")
        < res.extracted_text.index("Laptop | 1200")
        < res.extracted_text.index("Confidential Footer")
    )

    empty = tmp_path / "empty.docx"
    _make_docx(empty)
    res_empty = extractor.extract(empty)
    assert res_empty.status is ExtractionStatus.EMPTY

    corrupt = tmp_path / "corrupt.docx"
    corrupt.write_bytes(b"definitely not a zip archive")
    res_corrupt = extractor.extract(corrupt)
    assert res_corrupt.status is ExtractionStatus.FAILED


# --- TXT ---


def test_txt_encodings_empty_and_binary_rejection(tmp_path: Path) -> None:
    extractor = DocumentExtractor()

    utf8_file = tmp_path / "utf8.txt"
    utf8_file.write_text("Hello world café", encoding="utf-8")
    res_utf8 = extractor.extract(utf8_file)
    assert res_utf8.status is ExtractionStatus.SUCCESS
    assert res_utf8.char_count == len("Hello world café")
    assert res_utf8.word_count == 3
    assert res_utf8.metadata["encoding"] == "utf-8-sig"

    bom_file = tmp_path / "bom.txt"
    bom_file.write_text("BOM content", encoding="utf-8-sig")
    res_bom = extractor.extract(bom_file)
    assert res_bom.status is ExtractionStatus.SUCCESS
    assert res_bom.extracted_text == "BOM content"
    assert not res_bom.extracted_text.startswith("\ufeff")

    cp1252_file = tmp_path / "win1252.txt"
    cp1252_file.write_bytes("Smart \x93quotes\x94 test".encode("latin-1"))
    res_cp = extractor.extract(cp1252_file)
    assert res_cp.status is ExtractionStatus.SUCCESS
    assert res_cp.metadata["encoding"] == "cp1252"

    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    res_empty = extractor.extract(empty)
    assert res_empty.status is ExtractionStatus.EMPTY

    binary = tmp_path / "binary.txt"
    binary.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00")
    res_bin = extractor.extract(binary)
    assert res_bin.status is ExtractionStatus.FAILED
    assert "binary" in (res_bin.error_message or "").lower()


# --- CSV ---


def test_csv_delimiters_bom_empty_malformed_and_row_limit(tmp_path: Path) -> None:
    extractor = DocumentExtractor()

    standard = tmp_path / "standard.csv"
    standard.write_text("name,role\nAlice,Engineer\nBob,Designer\n", encoding="utf-8")
    res_std = extractor.extract(standard)
    assert res_std.status is ExtractionStatus.SUCCESS
    assert "Columns: name | role" in res_std.extracted_text
    assert "Alice | Engineer" in res_std.extracted_text
    assert res_std.metadata["delimiter"] == ","
    assert res_std.metadata["rows_processed"] == 3

    semi = tmp_path / "semi.csv"
    semi.write_text("item;price\nBook;15\nPen;3\n", encoding="utf-8-sig")
    res_semi = extractor.extract(semi)
    assert res_semi.status is ExtractionStatus.SUCCESS
    assert res_semi.metadata["delimiter"] == ";"
    assert "Columns: item | price" in res_semi.extracted_text

    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    res_empty = extractor.extract(empty)
    assert res_empty.status is ExtractionStatus.EMPTY

    malformed = tmp_path / "malformed.csv"
    malformed.write_text("a,b,c\n1,2\n3,4,5,6\n", encoding="utf-8")
    res_mal = extractor.extract(malformed)
    assert res_mal.status is ExtractionStatus.SUCCESS
    assert res_mal.metadata["malformed_rows"] == 2

    large = tmp_path / "large.csv"
    rows = ["id,value"] + [f"{i},row_{i}" for i in range(100)]
    large.write_text("\n".join(rows), encoding="utf-8")
    limited = DocumentExtractor(ExtractionLimits(max_csv_rows=10)).extract(large)
    assert limited.status is ExtractionStatus.SUCCESS
    assert limited.is_truncated is True
    assert limited.metadata["rows_processed"] == 10
    assert limited.metadata["truncation_reason"] == "max_csv_rows"


# --- Explorer Background Extraction Integration ---


def test_explorer_selects_and_extracts_supported_and_unsupported_files(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    txt_file = tmp_path / "note.txt"
    txt_file.write_text("Background extraction works cleanly.", encoding="utf-8")
    png_file = tmp_path / "image.png"
    png_file.write_bytes(b"\x89PNG\r\n\x1a\n")

    window = MainWindow()
    window.navigate_to("explorer")
    explorer = window.pages["explorer"]

    assert explorer.set_selected_folder(str(tmp_path)) is True
    scan_loop = QEventLoop()
    explorer.scan_completed.connect(lambda _r: scan_loop.quit())
    QTimer.singleShot(5000, scan_loop.quit)
    explorer.start_scan()
    scan_loop.exec()
    qt_app.processEvents()

    # Locate rows by filename
    rows_by_name = {
        explorer.table.item(r, 0).text(): r for r in range(explorer.table.rowCount())
    }

    # Unsupported file disables Extract Text
    explorer.table.selectRow(rows_by_name["image.png"])
    assert not explorer.extraction_panel.isHidden()
    assert not explorer.extraction_panel.extract_button.isEnabled()
    assert explorer.extraction_panel.status_badge.text() == "Unsupported"

    # Supported TXT file enables Extract Text and runs in background
    explorer.table.selectRow(rows_by_name["note.txt"])
    assert explorer.extraction_panel.extract_button.isEnabled()

    ext_loop = QEventLoop()
    explorer.extraction_completed.connect(lambda _r: ext_loop.quit())
    QTimer.singleShot(5000, ext_loop.quit)

    explorer.extraction_panel.extract_button.click()
    assert explorer.is_extracting is True
    # Duplicate request for same file must be rejected.
    assert explorer.start_extraction(str(txt_file.resolve())) is False
    ext_loop.exec()
    qt_app.processEvents()

    assert "Background extraction works cleanly." in explorer.extraction_panel.preview_text.toPlainText()
    assert explorer.extraction_panel.status_badge.text() == "Extracted"
    window.close()
