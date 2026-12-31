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

## Duplicate Detection (Phase 4)

Read-only exact duplicate detection using a multi-stage algorithm:
1. Group scanned files inside the selected root by byte size.
2. Exclude files with unique sizes.
3. Compute chunked SHA-256 digests (default 1 MiB chunks) only for potential duplicates.
4. Re-check file size and modification timestamp before and after hashing; discard unreliable hashes if a file changes during read.
5. Group verified matching digests and return groups with two or more files, showing duplicated storage and copy counts in the **Explorer** duplicate panel.

No files are ever automatically selected, moved, or deleted.

## Local LLM Classification (Phase 5)

Sortsmith integrates with a local **Ollama** runtime (`http://127.0.0.1:11434`) to classify scanned files without sending data to external APIs.

Default model: `qwen2.5:3b` (configurable in **AI Organizer**).

```powershell
# Pull the default model in Ollama
ollama pull qwen2.5:3b
ollama list
```

Controlled category taxonomy:
- `Work`, `Education`, `Finance`, `Personal`, `Projects`, `Media`, `Software and Development`, `Other`

Safeguards:
- Strict JSON schema validation and allowlisted category enforcement
- Extracted document content is isolated inside `<untrusted_document_content>` tags and never placed in system prompts
- Conservative sequential batch inference on a background thread with progress and cancellation
- Reuses cached extraction results during a session; unsupported formats are classified from metadata only
- Never runs automatically during scanning; never executes filesystem commands

## Agent & Organization Planning (Phase 6)

Sortsmith includes a transparent planning layer (`app/agent/`) that converts natural-language instructions into validated, proposal-only organization plans:

1. **Intent parsing (`intent_parser.py`):** Translates user instructions via local Ollama into logical folder names and category/keyword/extension rules. Document content is never placed inside the intent system prompt.
2. **Deterministic planning & validation (`plan_generator.py`):** Resolves proposed destinations strictly inside the selected root, rejects path traversal/absolute external paths/invalid Windows folder names, detects existing destination paths and duplicate destination filenames, and marks uncertain files as `Needs review`.
3. **Plan preview (`AI Organizer`):** Displays proposed actions, statuses (`Proposed`, `Validated`, `Invalid`, `Needs review`), reasons, warnings, and a **Reject Plan** action. No folders are created and no files are moved.

## Safe Execution, Journal & Undo (Phase 7)

Sortsmith executes only explicitly user-approved, validated `MOVE` actions using deterministic Python services (`operation_validator.py`, `operation_executor.py`, `undo_service.py`):

- **Explicit approval:** Requires clicking **Approve & Execute Plan** and confirming the summary dialog.
- **Just-in-time validation:** Revalidates source existence, root containment, absence of symlinks/junctions, file size/hash consistency, and destination non-existence immediately before each move.
- **Atomic & cross-filesystem safety:** Uses `os.rename` on the same filesystem (never overwrites). Cross-filesystem moves copy to a unique temp file, verify size and SHA-256, rename into place, and only then remove the source inside the controlled move.
- **SQLite operation journal (`data/sortsmith.db`):** Records `PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `ROLLED_BACK`, and `NEEDS_RECOVERY` states without storing document contents.
- **Safe undo & restart recovery:** Restores completed moves only when the original path is free and inside root. Incomplete operations after restart are inspected without overwriting or deleting files.

Rollback cannot be guaranteed if a file is externally moved, deleted, modified, or if another file occupies the original path.

## Complete User Workflow (Phase 8)

1. Launch Sortsmith (`python -m app.main`).
2. Select a workspace folder from **Dashboard** or **Explorer**.
3. Click **Scan Folder** to recursively inspect files (Dashboard updates live with real counts, size, supported documents, and last scan time).
4. Search and filter discovered files in **Explorer**.
5. Select any PDF, DOCX, TXT, or CSV file and click **Extract Text** to preview content read-only.
6. Click **Find Duplicates** to identify exact SHA-256 duplicates without modifying or deleting files.
7. Check local Ollama model readiness in **AI Organizer** (`qwen2.5:3b` default, configurable) and click **Classify Files** in **Explorer**.
8. Enter natural-language organization instructions in **AI Organizer** and click **Generate Plan**.
9. Review proposed moves, validation statuses (`Proposed`, `Validated`, `Invalid`, `Needs review`), reasons, and warnings.
10. Click **Approve & Execute Plan** and confirm inside the summary dialog.
11. Monitor safe background execution progress (cancellable cleanly between operations).
12. Inspect persisted operation records in **Activity History** and Dashboard's **Recent Activity**.
13. Undo completed moves safely when the original path remains free.

Keyboard shortcuts: `Ctrl+1` (Dashboard), `Ctrl+2` (Explorer), `Ctrl+3` (AI Organizer), `Ctrl+4` (Activity History).

## Known Limitations

- OCR for scanned/image-only PDFs is not implemented.
- Classification and intent parsing require a running local Ollama instance with the selected model installed.
- PyInstaller packaging and final optimization are deferred to Phase 9.

## Current Development Phase

- **Phase 0: Repository and Environment Setup** — Complete (`9b16763`).
- **Phase 1: Desktop Application Foundation** — Complete (`bfd62fa`).
- **Phase 2: Filesystem Scanning** — Complete (`e0d4f56`).
- **Phase 3: Document Content Extraction** — Complete (`d0b8d9e`).
- **Phase 4: Duplicate Detection** — Complete (`53af51f`).
- **Phase 5: Local LLM Integration & File Classification** — Complete (`e82f9c6`).
- **Phase 6: Agent & Organization Planner** — Complete (`8e8aabf`).
- **Phase 7: Safe Execution & Undo** — Complete (`9ada5f8`).
- **Phase 8: Full UI Integration** — Complete.

