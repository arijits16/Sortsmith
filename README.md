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

## Current Development Phase

- **Phase 0: Repository and Environment Setup** — Complete (`9b16763`).
- **Phase 1: Desktop Application Foundation** — Complete (awaiting approval to begin Phase 2).

