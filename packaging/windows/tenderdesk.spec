# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the TenderDesk Windows executable.

Build (from the repository root, after `cd frontend && npm run build`):

    pyinstaller packaging/windows/tenderdesk.spec --noconfirm

The resulting single-file executable starts the portal and opens the browser.
"""
import importlib.util
import os
import tempfile
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve().parent.parent
FRONTEND_DIST = ROOT / "frontend" / "dist"
TEMPLATES = ROOT / "backend" / "app" / "templates"
ENTRY = ROOT / "packaging" / "windows" / "entry.py"
META_DIR = Path(tempfile.mkdtemp(prefix="tenderdesk-build-"))

if not (FRONTEND_DIST / "index.html").exists():
    raise SystemExit("Frontend build missing. Run: cd frontend && npm ci && npm run build")


def _load_build_metadata():
    path = Path(SPECPATH) / "build_metadata.py"
    spec = importlib.util.spec_from_file_location("tenderdesk_build_metadata", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_build_metadata = _load_build_metadata()
_build = _build_metadata.resolve_build_metadata(ROOT)
VERSION = str(_build["version"])
COMMIT = str(_build["commit"])
VERSION_FILE = _build_metadata.write_version_resource(META_DIR / "version_info.txt", VERSION, COMMIT)
BUILD_INFO_FILE = _build_metadata.write_build_info(
    META_DIR / "build_info.json", VERSION, COMMIT, int(_build["build"])
)

datas = [
    (str(TEMPLATES), "app/templates"),
    (str(FRONTEND_DIST), "frontend/dist"),
    (str(BUILD_INFO_FILE), "app"),
]
binaries = []
hiddenimports = [
    "app.main",
    "app.launcher",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "sqlalchemy.dialects.sqlite",
    "multipart",
    "python_multipart",
]
hiddenimports += collect_submodules("uvicorn")

# Bundle Playwright (GeM browser scraping) unless explicitly skipped. The
# browser itself is not bundled; Chrome is used via GEM_BROWSER_CHANNEL=chrome.
if os.environ.get("TENDERDESK_SKIP_PLAYWRIGHT") != "1":
    try:
        pw_datas, pw_binaries, pw_hidden = collect_all("playwright")
        datas += pw_datas
        binaries += pw_binaries
        hiddenimports += pw_hidden
    except Exception:  # noqa: BLE001 - Playwright is optional
        pass

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT / "backend")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "IPython"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TenderDesk",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
    version=str(VERSION_FILE),
)
