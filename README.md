# Sortsmith

**Less clutter. More structure.**

Sortsmith is a local, AI-powered Windows desktop file management and organization application. It scans local directories, extracts file metadata and supported document content, classifies files, detects exact duplicates, and generates explainable organization plans from natural-language instructions. Users review and explicitly approve proposed changes before execution.

## Technology Stack

- **Language:** Python 3.12+ (target: Python 3.12.10)
- **Desktop UI:** PySide6 (Windows)
- **Persistence:** SQLite (`sqlite3` standard library)
- **Local LLM Runtime:** Ollama (default target model: Qwen 2.5 3B Instruct, configurable)
- **Document Extraction (planned):** PyMuPDF (PDF), `python-docx` (DOCX), stdlib (TXT, CSV)
- **Testing:** pytest
- **Packaging (planned):** PyInstaller (Windows)

## Development Environment Setup

Prerequisites:
- Python 3.12 or newer
- Git
- Ollama (for AI phases; see `AGENTS.md`)

Create the virtual environment and install initial dependencies in Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Windows PowerShell Activation

```powershell
.\.venv\Scripts\Activate.ps1
```

## Running the Application

```powershell
.\.venv\Scripts\Activate.ps1
python -m app.main
```

## Running Tests

```powershell
.\.venv\Scripts\Activate.ps1
pytest
```

## Project Structure

```text
Sortsmith/
├── app/
│   ├── ui/
│   │   ├── pages/
│   │   ├── widgets/
│   │   └── styles/
│   ├── core/
│   ├── agent/
│   ├── services/
│   ├── database/
│   ├── utils/
│   └── main.py
├── tests/
├── docs/
├── data/
├── samples/
│   └── sample_files/
├── AGENTS.md
├── README.md
└── requirements.txt
```

## Installing Dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Dependencies installed:
- `PySide6` (desktop UI)
- `pytest` (automated tests)
- `PyMuPDF` (PDF text extraction)
- `python-docx` (DOCX text extraction)

## Current Scanning Capabilities (Phase 2)

- Native Windows folder selection via `QFileDialog`
- Read-only recursive directory traversal using iterative `os.scandir()` (never modifies, moves, renames, or deletes files)
- Structured metadata collection: filename, absolute path, extension, byte size, modified timestamp, parent directory, relative location, and extension-based category
- Safe handling of spaces, Unicode paths, `PermissionError` / `OSError`, disappearing files, and skipping of symlinks/Windows junctions
- Non-blocking background execution using `QThread` + `ScanWorker` with progress indication and cooperative cancellation
- Live Explorer search by filename and filtering by category (`Documents`, `Spreadsheets`, `Presentations`, `Images`, `Videos`, `Audio`, `Archives`, `Code`, `Other`)

## Document Content Extraction (Phase 3)

Sortsmith supports read-only, user-initiated text extraction from discovered files in the **File Explorer** preview panel:

| Format | Library | Notes |
| --- | --- | --- |
| PDF (`.pdf`) | PyMuPDF (`fitz`) | Preserves page boundaries; reports page counts; no OCR on image-only pages |
| DOCX (`.docx`) | `python-docx` | Paragraphs, tables in reading order, and deduplicated headers/footers |
| TXT (`.txt`) | Python stdlib | UTF-8/BOM, UTF-16 BOM, `cp1252`, `latin-1` fallback with binary rejection |
| CSV (`.csv`) | Python stdlib `csv` | Delimiter sniffing (`,`, `;`, tab, `\|`), row cap, graceful malformed row handling |

Safeguards:
- Configurable file-size limit (default 25 MB; returns `TOO_LARGE`)
- Configurable character limit (default 100,000 chars), PDF page cap (200), and CSV row cap (1,000) with explicit truncation metadata
- Never runs automatically during scanning, never modifies files, never executes embedded content, and never logs full extracted text

## Known Limitations

- OCR for scanned/image-only PDFs is not implemented.
- SHA-256 duplicate detection, Ollama AI classification, semantic search, organization planning, safe file movement, undo, and SQLite persistence belong to later phases.
- Dashboard statistics remain placeholder (`—`) until later integration.
- Inaccessible directories/files are logged and counted as non-fatal scan errors.

## Current Development Phase

- **Phase 0: Repository and Environment Setup** — Complete (`9b16763`).
- **Phase 1: Desktop Application Foundation** — Complete (`bfd62fa`).
- **Phase 2: Filesystem Scanning** — Complete (`e0d4f56`).
- **Phase 3: Document Content Extraction** — Complete (awaiting approval to begin Phase 4).

