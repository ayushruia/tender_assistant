"""Health and capability endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..services.llm import llm, PROVIDER_MAP
from ..version import APP_VERSION, APP_COMMIT, version_info

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {
        "ok": True,
        "app": settings.app_name,
        "version": APP_VERSION,
        "commit": APP_COMMIT,
    }


@router.get("/system/status")
def system_status(db: Session = Depends(get_db)):
    try:
        import playwright  # noqa: F401

        browser = True
    except ImportError:
        browser = False
    llm.load_from_db(db)
    return {
        "version": APP_VERSION,
        "build": version_info(),
        "llm_mode": "llm" if llm.available else "guided",
        "llm_model": llm.model if llm.available else None,
        "llm_provider": PROVIDER_MAP[llm.provider].label if llm.provider in PROVIDER_MAP else "Guided",
        "browser_scraping": browser,
        "gem_base_url": settings.gem_base_url,
        "data_dir": str(settings.data_dir),
    }
