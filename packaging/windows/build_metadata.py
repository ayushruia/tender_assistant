"""Build-time metadata helpers for the Windows executable.

Version scheme: ``<VERSION>-build.<commit-count>.g<short-sha>``, where
``VERSION`` is the base SemVer (MAJOR.MINOR.PATCH) committed at the repo root.
Every commit therefore gets a deterministic, unique SemVer pre-release tag
(``v0.1.0-build.4.gc622ad7``) suitable for a GitHub Release.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

_CORE_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-build\.(\d+))?")


def parse_windows_version(version: str) -> tuple[int, int, int, int]:
    """Return the numeric ``(major, minor, patch, build)`` tuple for Windows."""
    match = _CORE_VERSION.match(version.strip())
    if not match:
        raise ValueError(f"Unsupported version string: {version!r}")
    major, minor, patch = (int(part) for part in match.group(1, 2, 3))
    build = int(match.group(4) or 0)
    return major, minor, patch, build


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def resolve_build_metadata(root: Path) -> dict[str, object]:
    """Resolve version/commit/build from CI env vars or the local git checkout."""
    version = os.environ.get("TENDERDESK_VERSION", "").strip()
    commit = os.environ.get("TENDERDESK_COMMIT", "").strip()
    build_raw = os.environ.get("TENDERDESK_BUILD_NUMBER", "").strip()

    version_file = root / "VERSION"
    base = version_file.read_text(encoding="utf-8").strip() if version_file.exists() else "0.0.0"
    if not commit:
        commit = _git(root, "rev-parse", "HEAD")
    if not build_raw:
        build_raw = _git(root, "rev-list", "--count", "HEAD")
    try:
        build = int(build_raw or "0")
    except ValueError:
        build = 0

    if not version:
        if commit:
            short_sha = _git(root, "rev-parse", "--short=7", "HEAD") or commit[:7]
            version = f"{base}-build.{build}.g{short_sha}"
        else:
            version = f"{base}-dev"
    return {"version": version, "commit": commit, "build": build}


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def write_version_resource(dest: Path, version: str, commit: str = "") -> Path:
    """Write a PyInstaller ``VSVersionInfo`` file for the executable metadata."""
    major, minor, patch, build = parse_windows_version(version)
    numeric = f"{major}.{minor}.{patch}.{build}"
    comments = f"Commit {commit}" if commit else ""
    strings = [
        ("CompanyName", "TenderDesk"),
        ("FileDescription", "TenderDesk - GeM tender submission portal"),
        ("FileVersion", numeric),
        ("InternalName", "TenderDesk"),
        ("LegalCopyright", ""),
        ("OriginalFilename", "TenderDesk.exe"),
        ("ProductName", "TenderDesk"),
        ("ProductVersion", version),
        ("Comments", comments),
    ]
    string_structs = ",\n            ".join(
        f"StringStruct('{_escape(key)}', '{_escape(value)}')" for key, value in strings
    )
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, {build}),
    prodvers=({major}, {minor}, {patch}, {build}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [
            {string_structs}
          ]
        )
      ]
    ),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    return dest


def write_build_info(dest: Path, version: str, commit: str = "", build: int = 0) -> Path:
    """Write runtime build metadata bundled into the frozen application."""
    import json

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps({"version": version, "commit": commit, "build": build}, indent=2) + "\n",
        encoding="utf-8",
    )
    return dest
