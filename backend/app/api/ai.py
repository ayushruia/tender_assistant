"""AI provider configuration endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import AIProviderOut, AISettingsIn, AISettingsOut
from ..services import llm as llm_service

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/providers", response_model=list[AIProviderOut])
def list_providers(db: Session = Depends(get_db)):
    return llm_service.provider_catalog(db)


@router.get("/settings", response_model=AISettingsOut)
def read_settings(db: Session = Depends(get_db)):
    llm_service.llm.load_from_db(db)
    return llm_service.llm.snapshot()


@router.put("/settings", response_model=AISettingsOut)
def update_settings(payload: AISettingsIn, db: Session = Depends(get_db)):
    return llm_service.save_settings(db, payload.provider, payload.model, payload.api_key)
