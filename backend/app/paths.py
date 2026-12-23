"""Filesystem locations that work from source and inside a PyInstaller bundle."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Directory that contains the bundled resources (the extraction dir for onefile)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent  # backend/


def app_root() -> Path:
    if is_frozen():
        return bundle_root() / "app"
    return Path(__file__).resolve().parent  # backend/app


def frontend_dist() -> Path:
    if is_frozen():
        return bundle_root() / "frontend" / "dist"
    return Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


def default_data_dir() -> Path:
    """Writable data directory: LOCALAPPDATA on Windows, XDG data on Linux."""
    if not is_frozen():
        return Path(__file__).resolve().parent.parent / "data"
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "TenderDesk" / "data"
