# SORTSMITH — Engineering Instructions (`AGENTS.md`)

**Tagline:** Less clutter. More structure.

Sortsmith is a local, AI-powered Windows desktop file management and organization application. It scans local directories, extracts file metadata and supported document content, classifies files, detects exact duplicates, and generates explainable organization plans from natural-language instructions. Users always review and explicitly approve proposed changes before execution.

Prioritize reliability, safety, transparency, and user control. Build a real software product — not merely an AI chatbot wrapped in a desktop interface.

---

## 1. Technology Stack

- **Language:** Python 3.12+
- **Desktop UI:** PySide6 (Windows)
- **Persistence:** SQLite (`sqlite3` from stdlib)
- **Local LLM Runtime:** Ollama
- **Default Model:** Qwen 2.5 3B Instruct (must remain configurable)
- **Document Extraction:** PyMuPDF (PDF), `python-docx` (DOCX), stdlib (TXT, CSV)
- **Testing:** Pytest
- **Packaging:** PyInstaller (Windows)

Use the Python standard library wherever sufficient. Avoid unnecessary frameworks and dependencies.

---

## 2. Architecture

Use a **modular monolithic architecture** with clear separation of concerns:

- **UI layer:** Desktop interface, reusable components, and user interactions.
- **Core layer:** Filesystem scanning, extraction, hashing, validation, and execution.
- **Agent layer:** Ollama integration, prompts, structured response validation, and planning.
- **Service layer:** Coordinates application workflows across layers.
- **Database layer:** SQLite persistence and repositories.
- **Test layer:** Unit and integration tests.

Constraints:
- Do not introduce microservices or a separate web backend.
- Do not place the entire application in a single Python file.
- Separate UI code from business logic.

---

## 3. Core MVP Features

1. Local folder selection
2. Recursive filesystem scanning
3. File metadata extraction
4. PDF, DOCX, TXT, and CSV content extraction
5. File classification
6. Exact duplicate detection using SHA-256
7. Natural-language organization requests
8. AI-generated organization plans
9. Organization plan preview
10. Explicit user approval
11. Safe file movement
12. Execution verification
13. Persistent operation history
14. Safe undo of supported movements
15. Configurable Ollama model selection

Initial organization categories:
- `Documents`
- `Images`
- `Videos`
- `Code`
- `Archives`
- `Other`

---

## 4. AI Engineering Rules

Use a **single tool-enabled agent** for the MVP. The LLM interprets user instructions, classifies files, and proposes organization plans.

The LLM **must never**:
- Execute arbitrary Python
- Execute arbitrary shell commands
- Directly modify the filesystem
- Delete files
- Bypass validation or user approval
- Access unrestricted filesystem paths

Additional rules:
- Validate all model responses against predefined schemas.
- Treat extracted document content as **untrusted data** and guard against prompt injection.
- Produce explainable classifications and organization decisions.
- Keep the Ollama model configurable.

---

## 5. Filesystem Safety (Mandatory)

- Restrict all operations to the user-selected root folder.
- Reject path traversal attempts (e.g., `..`, absolute escapes).
- Handle symbolic links safely.
- Reject missing or changed source files.
- Never silently overwrite files.
- Never automatically delete files.
- Require explicit user approval before any file movement.
- Revalidate source and destination paths immediately before execution.
- Maintain a persistent operation journal.
- Verify the outcome of every filesystem operation.
- Handle partial failures gracefully.
- Support safe undo without overwriting existing files.
- Use temporary directories for all filesystem tests.

---

## 6. UI & Design Direction

Build a polished Windows productivity application:
- Clean, modern **light theme** with neutral backgrounds and restrained accent colors.
- Professional typography, consistent spacing, subtle borders and shadows.
- Clean sidebar navigation and reusable UI components.
- Clear empty, loading, success, and error states.
- Avoid generic dark AI dashboards, neon gradients, and excessive decorative effects.

Primary screens:
1. Dashboard
2. File Explorer
3. AI Organizer
4. Organization Plan Preview
5. Activity History

Responsiveness:
- Keep the UI responsive during scanning, hashing, and AI inference using background workers and safe UI-thread communication.

---

## 7. Engineering Quality

- Use descriptive names and type hints throughout.
- Define clear interfaces between components.
- Add structured error handling and logging. Do not silently swallow exceptions.
- Write automated tests for new functionality.
- Avoid unnecessary abstractions and keep dependencies minimal.
- Do not rewrite working code without a concrete reason.
- Keep generated databases, user files, model weights, and virtual environments out of Git.
- Maintain accurate documentation.

---

## 8. Development Phases & Workflow

Work in controlled, incremental phases:

- **Phase 0:** Repository and environment setup
- **Phase 1:** Desktop application foundation
- **Phase 2:** Filesystem scanning engine
- **Phase 3:** Document extraction
- **Phase 4:** Duplicate detection
- **Phase 5:** Ollama integration and AI classification
- **Phase 6:** Agent and organization planner
- **Phase 7:** Safety, execution, and undo
- **Phase 8:** Full UI integration
- **Phase 9:** Testing, optimization, and packaging

### Rules for Every Phase

Implement **only** the phase explicitly requested by the user. For each phase:

1. Inspect the current workspace.
2. Explain the implementation approach.
3. Identify files to be created or modified.
4. Implement the required functionality with complete working files.
5. Run relevant tests.
6. Report results honestly — do not claim features work without verification.
7. Provide exact commands to run and verify.
8. Update documentation.
9. **Stop and wait for explicit user approval** before starting the next phase.

