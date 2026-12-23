"""Health and capability endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from ..config import settings
from ..services.llm import llm

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"ok": True, "app": settings.app_name}


@router.get("/system/status")
def system_status():
    try:
        import playwright  # noqa: F401

        browser = True
    except ImportError:
        browser = False
    return {
        "llm_mode": "llm" if llm.available else "guided",
        "llm_model": llm.model if llm.available else None,
        "browser_scraping": browser,
        "gem_base_url": settings.gem_base_url,
        "data_dir": str(settings.data_dir),
    }
