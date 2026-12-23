"""V2 insights endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Tender
from ..schemas import InsightsOut
from ..services.company import get_or_create_company
from ..services.insights import insights_for

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("/{tender_id}", response_model=InsightsOut)
def tender_insights(tender_id: int, db: Session = Depends(get_db)):
    tender = db.get(Tender, tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    company = get_or_create_company(db)
    return insights_for(db, tender, company)
