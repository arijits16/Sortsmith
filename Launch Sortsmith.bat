@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m app.main
) else (
    echo Sortsmith virtual environment ^(.venv^) not found.
    echo Please follow the setup instructions in README.md first.
    pause
)

