"""Build version metadata and health endpoint tests."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.version import APP_VERSION

ROOT = Path(__file__).resolve().parents[2]


def _load_build_metadata():
    path = ROOT / "packaging" / "windows" / "build_metadata.py"
    spec = importlib.util.spec_from_file_location("test_build_metadata", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_health_reports_version():
    with TestClient(app) as client:
        body = client.get("/api/health").json()
        assert body["ok"] is True
        assert body["version"] == APP_VERSION
        status = client.get("/api/system/status").json()
        assert status["version"] == APP_VERSION
        assert status["build"]["version"] == APP_VERSION


def test_build_metadata_version_resource_and_build_info(tmp_path):
    meta = _load_build_metadata()
    assert meta.parse_windows_version("0.1.0-build.4.gc622ad7") == (0, 1, 0, 4)
    assert meta.parse_windows_version("0.1.0-dev") == (0, 1, 0, 0)

    version = "0.1.0-build.4.gc622ad7"
    resource = meta.write_version_resource(tmp_path / "version_info.txt", version, "c622ad7")
    text = resource.read_text(encoding="utf-8")
    assert "filevers=(0, 1, 0, 4)" in text
    assert "StringStruct('ProductVersion', '0.1.0-build.4.gc622ad7')" in text

    info = meta.write_build_info(tmp_path / "build_info.json", version, "c622ad7", 4)
    assert '"version": "0.1.0-build.4.gc622ad7"' in info.read_text(encoding="utf-8")


def test_release_version_resolution_from_env(monkeypatch, tmp_path):
    meta = _load_build_metadata()
    (tmp_path / "VERSION").write_text("0.2.0\n", encoding="utf-8")
    monkeypatch.setenv("TENDERDESK_VERSION", "0.2.0-build.7.gabc1234")
    monkeypatch.setenv("TENDERDESK_COMMIT", "abc1234" + "0" * 33)
    monkeypatch.setenv("TENDERDESK_BUILD_NUMBER", "7")
    resolved = meta.resolve_build_metadata(tmp_path)
    assert resolved["version"] == "0.2.0-build.7.gabc1234"
    assert resolved["build"] == 7
