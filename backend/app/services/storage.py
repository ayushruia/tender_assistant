"""File storage helpers for uploaded and generated documents."""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..config import settings


@dataclass
class SavedFile:
    path: Path
    filename: str
    sha256: str
    size: int


def safe_filename(name: str) -> str:
    name = Path(name or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" ._")
    return cleaned or "document"


def save_bytes(data: bytes, filename: str, subdir: str = "misc") -> SavedFile:
    target_dir = settings.uploads_dir / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    original = safe_filename(filename)
    stored_name = f"{uuid.uuid4().hex[:10]}_{original}"
    path = target_dir / stored_name
    path.write_bytes(data)
    return SavedFile(
        path=path,
        filename=original,
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
    )


def generated_path(filename: str) -> Path:
    settings.generated_dir.mkdir(parents=True, exist_ok=True)
    return settings.generated_dir / filename


def relative_to_data(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(settings.data_dir.resolve()))
    except ValueError:
        return str(path)


def absolute_from_data(relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute():
        return path
    return settings.data_dir / path
