"""Application metadata and PyInstaller-safe resource/data path helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Sortsmith"
APP_VERSION = "1.0.0"
APP_TAGLINE = "Less clutter. More structure."


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller-packaged executable."""
    return bool(getattr(sys, "frozen", False))


def get_base_dir() -> Path:
    """Return the root directory containing bundled application resources."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_resource_path(relative_path: str | Path) -> Path:
    """Resolve a read-only bundled resource path for both dev and frozen builds."""
    return get_base_dir() / relative_path


def get_app_data_dir() -> Path:
    """Return the writable directory for persistent SQLite data.

    In packaged Windows builds, stores data under `%LOCALAPPDATA%\\Sortsmith`
    rather than next to the executable. In development, uses `<repo>/data`.
    """
    if is_frozen():
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_NAME
        return Path.home() / f".{APP_NAME.lower()}"
    return get_base_dir() / "data"

