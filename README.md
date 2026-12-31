# Sortsmith

**Less clutter. More structure.**

Sortsmith is a local, AI-powered Windows desktop file management and organization application. It recursively scans local directories, extracts text from supported documents, detects exact duplicates via SHA-256, classifies files using a local Ollama model, generates explainable organization plans from natural-language instructions, and executes **only user-approved** moves with a persistent SQLite journal and safe undo.

---

## Key Features

- **Workspace Dashboard:** Live metrics (total files, total size, supported documents, duplicates found, organized moves, last scan timestamp) and recent operation journal activity.
- **File Explorer:** Native folder picker (`QFileDialog`), read-only iterative recursive scanning, live filename search, category filter, and symlink/junction protection.
- **Document Content Extraction:** On-demand, read-only extraction for **PDF** (PyMuPDF), **DOCX** (`python-docx`), **TXT** (stdlib with binary rejection and encoding fallback), and **CSV** (stdlib `csv` with delimiter sniffing and row caps).
- **Exact Duplicate Detection:** Two-stage size pre-filtering + chunked SHA-256 hashing with pre/post metadata consistency checks.
- **Local AI Classification:** Local-only **Ollama** integration (`qwen2.5:3b` default, configurable) using strict JSON schema validation, allowlisted categories, and prompt-injection isolation.
- **Agent & Organization Planner:** Translates natural-language requests into logical folder rules, deterministically resolves destinations strictly within the selected root, flags conflicts/traversal/invalid names, and previews proposals before any change.
- **Safe Execution, Journal & Undo:** Explicit confirmation dialog, just-in-time TOCTOU revalidation, atomic same-filesystem `os.rename`, verified cross-filesystem (`EXDEV`) moves, SQLite WAL journal, safe non-overwriting undo, and startup incomplete-operation inspection.
- **Windows Packaging:** Distributable PyInstaller build with embedded icon, theme stylesheet, and `%LOCALAPPDATA%\Sortsmith` persistence.

---

## Architecture

Modular monolithic desktop application with strict separation of concerns:

```text
Sortsmith/
├── app/
│   ├── assets/             # Windows icon (sortsmith.ico)
│   ├── agent/              # Intent parser, plan generator, organization agent
│   ├── core/               # Reserved core package
│   ├── database/           # SQLite repositories (operations + app state)
│   ├── models/             # Immutable typed dataclasses and enums
│   ├── services/           # Scanner, extractor, duplicate detector, Ollama, classifier, executor, undo
│   ├── ui/
│   │   ├── pages/          # Dashboard, Explorer, AI Organizer, Activity History
│   │   ├── widgets/        # Reusable cards, dialogs, panels, sidebar, SVG icons
│   │   ├── workers/        # QThread background workers
│   │   ├── styles/         # Light-theme QSS stylesheet
│   │   └── main_window.py
│   ├── utils/              # PyInstaller-safe resource/data paths & app metadata
│   └── main.py
├── tests/                  # Automated unit, safety, UI, and integration tests
├── docs/
├── data/                   # Local dev SQLite DB (ignored by Git)
├── AGENTS.md
├── pyproject.toml
├── README.md
└── requirements.txt
```

---

## Technology Stack

- **Language:** Python 3.12+ (target: Python 3.12.10)
- **Desktop UI:** PySide6 (Windows)
- **Persistence:** SQLite (`sqlite3`, WAL mode)
- **Local LLM Runtime:** Ollama (`qwen2.5:3b` default, configurable)
- **Document Extraction:** PyMuPDF (`pymupdf`), `python-docx`, Python stdlib (TXT, CSV)
- **Testing:** pytest
- **Packaging:** PyInstaller (Windows `--onedir --windowed`)

---

## Prerequisites

- Windows 10/11
- Python 3.12 or newer (for development)
- Git
- **Ollama** (installed separately for AI classification and organization planning)

---

## Development Setup

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Ollama & Model Setup

Ollama and its model weights are **not** bundled inside the Sortsmith executable. Install Ollama separately, ensure the local service is running on `http://127.0.0.1:11434`, and pull a model:

```powershell
ollama pull qwen2.5:3b
ollama list
```

Any installed local Ollama model can be selected in **AI Organizer → Local Ollama Model**.

---

## Running & Testing

Run from source:
```powershell
.\.venv\Scripts\Activate.ps1
python -m app.main
```

Run the complete automated test suite (no live Ollama required; tests use mocks and isolated temporary directories):
```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```

Keyboard shortcuts:
- `Ctrl+1` — Dashboard
- `Ctrl+2` — Explorer
- `Ctrl+3` — AI Organizer
- `Ctrl+4` — Activity History

---

## Windows Packaging (PyInstaller)

Install PyInstaller in the virtual environment (if not already installed):
```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller
```

Build the standalone Windows folder bundle:
```powershell
.\.venv\Scripts\python.exe -m PyInstaller `
  --noconfirm --clean --onedir --windowed `
  --name Sortsmith `
  --icon app/assets/sortsmith.ico `
  --add-data "app/ui/styles/theme.qss;app/ui/styles" `
  --exclude-module pytest `
  --exclude-module PySide6.QtWebEngineCore `
  --exclude-module PySide6.QtWebEngineWidgets `
  --exclude-module PySide6.Qt3DCore `
  --exclude-module PySide6.Qt3DRender `
  --exclude-module PySide6.QtMultimedia `
  --exclude-module PySide6.QtQuick `
  --exclude-module PySide6.QtQml `
  app/main.py
```

Output executable:
```text
dist\Sortsmith\Sortsmith.exe
```

When running as a packaged executable, persistent SQLite data is stored under `%LOCALAPPDATA%\Sortsmith\sortsmith.db`.

---

## Complete User Workflow

1. Launch Sortsmith.
2. Select a workspace folder from **Dashboard** or **Explorer**.
3. Click **Scan Folder** to recursively inspect files and update live Dashboard stats.
4. Search and filter discovered files in **Explorer**.
5. Select any PDF, DOCX, TXT, or CSV file and click **Extract Text** for read-only preview.
6. Click **Find Duplicates** to locate exact SHA-256 duplicate groups.
7. Check Ollama status in **AI Organizer** and click **Classify Files** in **Explorer**.
8. Enter natural-language organization instructions and click **Generate Plan**.
9. Review proposed moves, validation statuses (`Proposed`, `Validated`, `Invalid`, `Needs review`), reasons, and warnings.
10. Click **Approve & Execute Plan** and confirm inside the summary dialog.
11. Monitor safe background execution progress (cancellable cleanly between operations).
12. Inspect persisted operation records in **Activity History** and Dashboard's **Recent Activity**.
13. Undo completed moves safely when the original path remains free.

---

## Security Considerations

- **Local-first:** No user files or document contents are sent to external APIs.
- **Root restriction & traversal guards:** All scans, duplicate checks, plans, executions, and undos stay within the selected root folder. Symlinks, Windows junctions, `..` traversal, external absolute/UNC paths, and reserved Windows device names are rejected.
- **No overwrite / no deletion:** Same-filesystem moves use `os.rename`; cross-filesystem moves copy to a temp file, verify size and SHA-256, rename into place, and only then unlink the source. There is no user-facing file deletion feature.
- **TOCTOU mitigation:** Source/destination invariants are revalidated immediately before each move.
- **Prompt-injection isolation:** Extracted document text is never placed in system prompts, is capped in length, has closing delimiter tags neutralized, and is wrapped as untrusted data. All LLM responses are strictly validated against JSON schemas and allowlisted categories.
- **Logging:** Full extracted document contents are never logged or stored in SQLite.

---

## Known Limitations

- OCR for scanned/image-only PDFs is not implemented.
- Password-protected PDFs cannot be decrypted.
- Ollama and model weights must be installed separately for AI classification and intent planning.
- Rollback cannot be guaranteed if a file is externally moved, deleted, modified, or replaced at its original path.
- Single-machine Windows desktop scope (no cloud sync or multi-user server).
- Build outputs (`build/`, `dist/`, `*.spec`) and local databases are excluded from Git.

---

## Development Phases

- **Phase 0:** Repository and Environment Setup — Complete (`9b16763`)
- **Phase 1:** Desktop Application Foundation — Complete (`bfd62fa`)
- **Phase 2:** Filesystem Scanning — Complete (`e0d4f56`)
- **Phase 3:** Document Content Extraction — Complete (`d0b8d9e`)
- **Phase 4:** Duplicate Detection — Complete (`53af51f`)
- **Phase 5:** Local LLM Integration & File Classification — Complete (`e82f9c6`)
- **Phase 6:** Agent & Organization Planner — Complete (`8e8aabf`)
- **Phase 7:** Safe Execution & Undo — Complete (`9ada5f8`)
- **Phase 8:** Full UI Integration — Complete (`d1c4f49`)
- **Phase 9:** Testing, Optimization & Windows Packaging — Complete

---

## Suggested Future Improvements

- Optional OCR support for scanned PDFs.
- Duplicate-hash SQLite caching to speed up repeated duplicate checks on large folders.
- User-configurable custom category taxonomies and persistent rule presets.
- Multi-step plan editing (excluding individual proposed moves before execution).
- Optional Windows installer (e.g., Inno Setup) wrapping `dist\Sortsmith\`.
