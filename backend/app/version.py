"""Application version metadata.

Resolution order:
1. ``TENDERDESK_VERSION`` (and related env vars) for CI/source overrides.
2. ``app/build_info.json`` bundled by the PyInstaller spec.
3. Repo-root ``VERSION`` with a ``-dev`` suffix for local source checkouts.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _read_build_info() -> dict[str, object]:
    env_version = os.environ.get("TENDERDESK_VERSION", "").strip()
    if env_version:
        try:
            build = int(os.environ.get("TENDERDESK_BUILD_NUMBER", "0") or 0)
        except ValueError:
            build = 0
        return {
            "version": env_version,
            "commit": os.environ.get("TENDERDESK_COMMIT", "").strip(),
            "build": build,
        }

    info_path = Path(__file__).resolve().parent / "build_info.json"
    if info_path.is_file():
        try:
            data = json.loads(info_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                return {
                    "version": str(data["version"]),
                    "commit": str(data.get("commit") or ""),
                    "build": int(data.get("build") or 0),
                }
        except (OSError, ValueError, TypeError):
            pass

    version_file = Path(__file__).resolve().parents[2] / "VERSION"
    try:
        base = version_file.read_text(encoding="utf-8").strip()
    except OSError:
        base = ""
    return {"version": f"{base}-dev" if base else "0.0.0-dev", "commit": "", "build": 0}


BUILD_INFO = _read_build_info()
APP_VERSION = str(BUILD_INFO["version"])
APP_COMMIT = str(BUILD_INFO["commit"])
APP_BUILD = int(BUILD_INFO["build"])


def version_info() -> dict[str, object]:
    return dict(BUILD_INFO)
