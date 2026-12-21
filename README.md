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

## Current Scanning Capabilities (Phase 2)

- Native Windows folder selection via `QFileDialog`
- Read-only recursive directory traversal using iterative `os.scandir()` (never modifies, moves, renames, or deletes files)
- Structured metadata collection: filename, absolute path, extension, byte size, modified timestamp, parent directory, relative location, and extension-based category
- Safe handling of spaces, Unicode paths, `PermissionError` / `OSError`, disappearing files, and skipping of symlinks/Windows junctions
- Non-blocking background execution using `QThread` + `ScanWorker` with progress indication and cooperative cancellation
- Live Explorer search by filename and filtering by category (`Documents`, `Spreadsheets`, `Presentations`, `Images`, `Videos`, `Audio`, `Archives`, `Code`, `Other`)

## Known Limitations

- Document content extraction, SHA-256 duplicate detection, Ollama AI classification, organization planning, safe file movement, undo, and SQLite persistence are not implemented yet and belong to later phases.
- Dashboard statistics remain placeholder (`—`) until later integration.
- Inaccessible directories/files are logged and counted as non-fatal scan errors.

## Current Development Phase

- **Phase 0: Repository and Environment Setup** — Complete (`9b16763`).
- **Phase 1: Desktop Application Foundation** — Complete (`bfd62fa`).
- **Phase 2: Filesystem Scanning** — Complete (awaiting approval to begin Phase 3).

