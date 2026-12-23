"""Chat session endpoints for the tender assistant."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChatMessage, ChatSession, Tender
from ..schemas import (
    ChatMessageIn,
    ChatMessageOut,
    ChatSessionIn,
    ChatSessionOut,
)
from ..services.chat_agent import create_session, post_message
from ..services.company import get_or_create_company

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/sessions", response_model=list[ChatSessionOut])
def list_sessions(tender_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(ChatSession)
    if tender_id is not None:
        query = query.filter(ChatSession.tender_id == tender_id)
    return query.order_by(ChatSession.id.desc()).all()


@router.post("/sessions", response_model=ChatSessionOut)
def new_session(payload: ChatSessionIn, db: Session = Depends(get_db)):
    if payload.tender_id is not None and db.get(Tender, payload.tender_id) is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return create_session(db, tender_id=payload.tender_id, title=payload.title)


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageOut])
def session_messages(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id)
        .all()
    )


@router.post("/sessions/{session_id}/messages", response_model=ChatMessageOut)
def send_message(session_id: int, payload: ChatMessageIn, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    company = get_or_create_company(db)
    return post_message(db, session, payload.content, company)
