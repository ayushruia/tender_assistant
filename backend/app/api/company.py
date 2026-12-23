"""Company profile and document endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Company, CompanyDocument, CompanyFact
from ..schemas import (
    CompanyDocumentOut,
    CompanyOut,
    CompanyUpdate,
    CompletenessOut,
    FactIn,
    FactOut,
)
from ..services.company import completeness, get_or_create_company, upsert_fact
from ..services.checklist import reevaluate_open_tenders
from ..services.extract import extract_text
from ..services.storage import save_bytes

router = APIRouter(prefix="/api/company", tags=["company"])


@router.get("", response_model=CompanyOut)
def read_company(db: Session = Depends(get_db)):
    return get_or_create_company(db)


@router.put("", response_model=CompanyOut)
def update_company(payload: CompanyUpdate, db: Session = Depends(get_db)):
    company = get_or_create_company(db)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(company, key, value)
    db.commit()
    db.refresh(company)
    reevaluate_open_tenders(db, company)
    return company


@router.get("/completeness", response_model=CompletenessOut)
def company_completeness(db: Session = Depends(get_db)):
    return completeness(get_or_create_company(db))


@router.get("/facts", response_model=list[FactOut])
def list_facts(db: Session = Depends(get_db)):
    company = get_or_create_company(db)
    return company.facts


@router.put("/facts", response_model=FactOut)
def save_fact(payload: FactIn, db: Session = Depends(get_db)):
    company = get_or_create_company(db)
    fact = upsert_fact(
        db,
        company,
        key=payload.key,
        value=payload.value,
        label=payload.label,
        category=payload.category,
        verified=payload.verified,
    )
    db.commit()
    db.refresh(fact)
    reevaluate_open_tenders(db, company)
    return fact


@router.delete("/facts/{key}")
def delete_fact(key: str, db: Session = Depends(get_db)):
    company = get_or_create_company(db)
    fact = next((f for f in company.facts if f.key == key), None)
    if fact:
        db.delete(fact)
        db.commit()
        reevaluate_open_tenders(db, company)
    return {"ok": True}


@router.get("/documents", response_model=list[CompanyDocumentOut])
def list_documents(db: Session = Depends(get_db)):
    company = get_or_create_company(db)
    return company.documents


@router.post("/documents", response_model=list[CompanyDocumentOut])
def upload_company_documents(
    files: list[UploadFile] = File(...),
    kind: str = Form("other"),
    db: Session = Depends(get_db),
):
    company = get_or_create_company(db)
    saved_records = []
    for upload in files:
        data = upload.file.read()
        saved = save_bytes(data, upload.filename or "document", "company")
        text, _pages = extract_text(saved.path, upload.content_type or "")
        record = CompanyDocument(
            company_id=company.id,
            kind=kind,
            filename=saved.filename,
            stored_path=str(saved.path),
            mime=upload.content_type or "application/octet-stream",
            size=saved.size,
            status="uploaded",
            extracted_text=text[:200000],
        )
        db.add(record)
        saved_records.append(record)
    db.commit()
    for record in saved_records:
        db.refresh(record)
    reevaluate_open_tenders(db, company)
    return saved_records


@router.get("/documents/{document_id}/download")
def download_company_document(document_id: int, db: Session = Depends(get_db)):
    record = db.get(CompanyDocument, document_id)
    if record is None or not record.stored_path:
        raise HTTPException(status_code=404, detail="Document not found")
    from pathlib import Path

    path = Path(record.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(path, filename=record.filename)


@router.delete("/documents/{document_id}")
def delete_company_document(document_id: int, db: Session = Depends(get_db)):
    record = db.get(CompanyDocument, document_id)
    if record:
        company = get_or_create_company(db)
        db.delete(record)
        db.commit()
        reevaluate_open_tenders(db, company)
    return {"ok": True}
