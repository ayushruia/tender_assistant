"""Runtime configuration, loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .paths import default_data_dir, frontend_dist, is_frozen


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Settings:
    app_name: str = "TenderDesk"
    data_dir: Path = field(default_factory=default_data_dir)
    frontend_dist: Path = field(default_factory=frontend_dist)

    # LLM (OpenAI-compatible). When api_key is empty the app runs in
    # deterministic fallback mode: heuristic extraction + guided advisor chat.
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"

    # GeM discovery
    gem_base_url: str = "https://bidplus.gem.gov.in"
    gem_browser_channel: str = ""  # e.g. "chrome" to use the installed Chrome
    gem_browser_executable: str = ""  # e.g. /usr/bin/chromium
    gem_browser_profile_dir: str = ""  # persisted GeM challenge cookies
    gem_browser_headless: bool = True
    gem_browser_cdp_url: str = ""  # attach to an already-running Chrome
    http_timeout: float = 20.0
    http_user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def generated_dir(self) -> Path:
        return self.data_dir / "generated"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "tenderdesk.sqlite3"

    @property
    def database_url(self) -> str:
        url = _env("TENDER_DATABASE_URL")
        if url:
            return url
        # as_posix keeps Windows paths valid inside a SQLAlchemy URL.
        return f"sqlite:///{self.db_path.as_posix()}"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.uploads_dir, self.generated_dir):
            path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = _env("TENDER_DATA_DIR")
        settings = cls(
            data_dir=Path(data_dir).expanduser() if data_dir else cls().data_dir,
            llm_api_key=_env("LLM_API_KEY"),
            llm_base_url=_env("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            llm_model=_env("LLM_MODEL", "gpt-4o-mini"),
            gem_browser_channel=_env("GEM_BROWSER_CHANNEL")
            or ("chrome" if is_frozen() and os.name == "nt" else ""),
            gem_browser_executable=_env("GEM_BROWSER_EXECUTABLE"),
            gem_browser_profile_dir=_env("GEM_BROWSER_PROFILE_DIR"),
            gem_browser_headless=_env("GEM_BROWSER_HEADLESS", "1") not in {"0", "false", "False"},
            gem_browser_cdp_url=_env("GEM_BROWSER_CDP_URL"),
        )
        settings.ensure_dirs()
        return settings


settings = Settings.from_env()
