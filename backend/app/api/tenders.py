"""Tender discovery, ingestion, analysis and generation endpoints."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import GeneratedDocument, Requirement, Tender, TenderDocument, TenderEvent
from ..schemas import (
    DiscoverIn,
    EventOut,
    GeneratedDocumentOut,
    GeneratedUpdate,
    ImportResult,
    RequirementOut,
    RequirementUpdate,
    TenderDetail,
    TenderOut,
    TenderUpdate,
)
from ..services import generator
from ..services.checklist import evaluate_tender
from ..services.company import get_or_create_company
from ..services.discovery import DiscoveredTender, DiscoveryError, discover
from ..services.extract import analyze_tender, extract_text
from ..services.import_source import fetch_url
from ..services.storage import absolute_from_data, save_bytes

router = APIRouter(prefix="/api/tenders", tags=["tenders"])


def _parse_datetime(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _get(db: Session, tender_id: int) -> Tender:
    tender = db.get(Tender, tender_id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender


def _create_from_discovery(db: Session, result: DiscoveredTender, source: str) -> Tender:
    existing = None
    if result.external_id:
        existing = (
            db.query(Tender)
            .filter(Tender.external_id == result.external_id, Tender.source == source)
            .first()
        )
    if existing:
        return existing
    tender = Tender(
        source=source,
        external_id=result.external_id,
        title=result.title or result.external_id or "Untitled tender",
        buyer=result.buyer,
        department=result.department,
        state=result.state,
        category=result.category,
        closing_at=_parse_datetime(result.closing_raw),
        url=result.url,
        status="discovered",
        raw=result.as_dict(),
    )
    db.add(tender)
    db.commit()
    db.refresh(tender)
    db.add(TenderEvent(tender_id=tender.id, kind="discovered", message=result.note or "Tender discovered"))
    db.commit()
    return tender


@router.get("", response_model=list[TenderOut])
def list_tenders(db: Session = Depends(get_db)):
    return db.query(Tender).order_by(Tender.updated_at.desc(), Tender.id.desc()).all()


@router.post("/discover")
def discover_tenders(payload: DiscoverIn, db: Session = Depends(get_db)):
    source = payload.source or "gem"
    mode = payload.mode or "auto"
    warning = ""
    results: list[DiscoveredTender]
    if source == "manual":
        results = [DiscoveredTender(external_id=payload.query, title=payload.query, note="Manual entry")]
    else:
        try:
            results = discover(payload.query, mode=mode)
        except DiscoveryError as exc:
            warning = str(exc)
            results = [
                DiscoveredTender(
                    external_id=payload.query if "/" in payload.query else "",
                    title=payload.query,
                    note="Created locally because discovery failed",
                )
            ]
    tenders = [_create_from_discovery(db, result, source) for result in results]
    return {"tenders": [TenderOut.model_validate(t) for t in tenders], "warning": warning}


@router.post("/import", response_model=ImportResult)
def import_tender(
    url: str = Form(""),
    title: str = Form(""),
    text: str = Form(""),
    files: list[UploadFile] | None = File(None),
    auto_prepare: bool = Form(True),
    db: Session = Depends(get_db),
):
    """Create a tender from a URL, uploaded documents and/or pasted text, then prepare it."""
    url = (url or "").strip()
    text = text or ""
    uploads = files or []
    if not url and not text.strip() and not uploads:
        raise HTTPException(status_code=400, detail="Provide a URL, a document or some text.")

    warning = ""
    source = "gem" if "gem.gov.in" in url else "import"
    derived_title = title.strip()
    if not derived_title:
        if uploads:
            derived_title = uploads[0].filename or "Imported tender"
        elif url:
            derived_title = url.rstrip("/").rsplit("/", 1)[-1] or url
        else:
            derived_title = (text.strip().splitlines()[0] if text.strip() else "Imported tender")[:120]

    bid_match = re.search(r"GEM/\d{4}/[A-Z]/\d+", f"{title} {url}", re.IGNORECASE)
    tender = Tender(
        source=source,
        external_id=bid_match.group(0).upper() if bid_match else "",
        title=derived_title[:512],
        url=url,
        status="importing",
        raw={"imported": True, "input_url": url},
    )
    db.add(tender)
    db.commit()
    db.refresh(tender)

    hashes: set[str] = set()

    def add_binary(filename: str, data: bytes, mime: str) -> None:
        saved = save_bytes(data, filename, f"tender_{tender.id}")
        if saved.sha256 in hashes:
            return
        hashes.add(saved.sha256)
        extracted, pages = extract_text(saved.path, mime)
        tender.documents.append(
            TenderDocument(
                kind="bid_document",
                filename=saved.filename,
                stored_path=str(saved.path),
                mime=mime,
                size=saved.size,
                pages=pages,
                sha256=saved.sha256,
                text=extracted,
            )
        )

    def add_inline(filename: str, content: str, kind: str = "web_page") -> None:
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if digest in hashes:
            return
        hashes.add(digest)
        tender.documents.append(
            TenderDocument(kind=kind, filename=filename, mime="text/plain", size=len(content), text=content)
        )

    for upload in uploads:
        add_binary(upload.filename or "document", upload.file.read(), upload.content_type or "application/octet-stream")

    if text.strip():
        add_inline("pasted_text.txt", text, kind="pasted_text")

    if url:
        fetched = fetch_url(url)
        warning = fetched.warning
        for name, data in fetched.files:
            add_binary(name, data, "application/pdf" if data[:4] == b"%PDF" else "text/html")
        if fetched.text.strip():
            add_inline("web_page.txt", fetched.text)

    if not tender.external_id:
        haystack = " ".join([title, url] + [document.text[:4000] for document in tender.documents if document.text])
        match = re.search(r"GEM/\d{4}/[A-Z]/\d+", haystack, re.IGNORECASE)
        if match:
            tender.external_id = match.group(0).upper()

    tender.status = "documents_uploaded" if tender.documents else "needs_documents"
    db.add(TenderEvent(tender_id=tender.id, kind="imported", message=f"Imported {len(tender.documents)} source document(s)"))
    db.commit()
    db.refresh(tender)

    if tender.documents and any(document.text.strip() for document in tender.documents):
        try:
            analyze_tender(db, tender)
        except ValueError as exc:
            warning = f"{warning} {exc}".strip()
        db.refresh(tender)
        company = get_or_create_company(db)
        evaluate_tender(db, tender, company)
        if auto_prepare and tender.requirements:
            generator.generate_documents(db, tender, company)
            evaluate_tender(db, tender, company)
        db.refresh(tender)
    elif not tender.documents:
        warning = f"{warning} No documents could be ingested.".strip()

    return ImportResult(
        tender=TenderDetail.model_validate(tender),
        warning=warning.strip(),
        prepared=bool(tender.generated_documents),
    )


@router.get("/{tender_id}", response_model=TenderDetail)
def get_tender(tender_id: int, db: Session = Depends(get_db)):
    return _get(db, tender_id)


@router.patch("/{tender_id}", response_model=TenderDetail)
def update_tender(tender_id: int, payload: TenderUpdate, db: Session = Depends(get_db)):
    tender = _get(db, tender_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(tender, key, value)
    db.commit()
    db.refresh(tender)
    return tender


@router.post("/{tender_id}/documents", response_model=TenderDetail)
def upload_documents(
    tender_id: int,
    files: list[UploadFile] = File(...),
    kind: str = Form("bid_document"),
    db: Session = Depends(get_db),
):
    tender = _get(db, tender_id)
    existing_hashes = {document.sha256 for document in tender.documents if document.sha256}
    for upload in files:
        data = upload.file.read()
        saved = save_bytes(data, upload.filename or "document", f"tender_{tender_id}")
        if saved.sha256 in existing_hashes:
            continue
        existing_hashes.add(saved.sha256)
        text, pages = extract_text(saved.path, upload.content_type or "")
        tender.documents.append(
            TenderDocument(
                kind=kind,
                filename=saved.filename,
                stored_path=str(saved.path),
                mime=upload.content_type or "application/octet-stream",
                size=saved.size,
                pages=pages,
                sha256=saved.sha256,
                text=text,
            )
        )
    tender.status = "documents_uploaded"
    db.add(TenderEvent(tender_id=tender.id, kind="documents", message=f"Uploaded {len(files)} document(s)"))
    db.commit()
    db.refresh(tender)
    return tender


@router.post("/{tender_id}/fetch-documents", response_model=TenderDetail)
def fetch_documents(tender_id: int, db: Session = Depends(get_db)):
    tender = _get(db, tender_id)
    if tender.source != "gem":
        raise HTTPException(status_code=400, detail="Only GeM tenders can be fetched automatically")
    from ..services.discovery.browser_gem import BrowserGemDiscovery

    discovery = BrowserGemDiscovery()
    if not discovery.available:
        raise HTTPException(
            status_code=400,
            detail="Browser scraping needs Playwright: pip install playwright && playwright install chromium",
        )
    try:
        downloads = discovery.fetch_documents(tender.url or tender.external_id)
    except DiscoveryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for filename, data in downloads:
        saved = save_bytes(data, filename, f"tender_{tender_id}")
        if any(document.sha256 == saved.sha256 for document in tender.documents):
            continue
        text, pages = extract_text(saved.path, "application/pdf" if filename.endswith(".pdf") else "")
        tender.documents.append(
            TenderDocument(
                kind="bid_document",
                filename=saved.filename,
                stored_path=str(saved.path),
                mime="application/pdf" if filename.endswith(".pdf") else "text/html",
                size=saved.size,
                pages=pages,
                sha256=saved.sha256,
                text=text,
            )
        )
    tender.status = "documents_uploaded"
    db.add(TenderEvent(tender_id=tender.id, kind="documents", message=f"Downloaded {len(downloads)} document(s) from GeM"))
    db.commit()
    db.refresh(tender)
    return tender


@router.post("/{tender_id}/analyze", response_model=TenderDetail)
def analyze(tender_id: int, db: Session = Depends(get_db)):
    tender = _get(db, tender_id)
    try:
        analyze_tender(db, tender)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    company = get_or_create_company(db)
    db.refresh(tender)
    evaluate_tender(db, tender, company)
    db.refresh(tender)
    return tender


@router.post("/{tender_id}/generate", response_model=list[GeneratedDocumentOut])
def generate(tender_id: int, all: bool = False, db: Session = Depends(get_db)):
    tender = _get(db, tender_id)
    company = get_or_create_company(db)
    if not tender.requirements:
        if not tender.documents:
            raise HTTPException(status_code=400, detail="Upload the bid document first, then generate the pack.")
        try:
            analyze_tender(db, tender)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.refresh(tender)
    produced = generator.generate_documents(db, tender, company, force_all=all)
    evaluate_tender(db, tender, company)
    db.add(TenderEvent(tender_id=tender.id, kind="generated", message=f"Generated {len(produced)} document(s)"))
    db.commit()
    return produced


@router.patch("/requirements/{requirement_id}", response_model=RequirementOut)
def update_requirement(requirement_id: int, payload: RequirementUpdate, db: Session = Depends(get_db)):
    requirement = db.get(Requirement, requirement_id)
    if requirement is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    if payload.status:
        requirement.status = payload.status
        if payload.status == "satisfied" and not payload.satisfied_by:
            requirement.satisfied_by = "manual: marked satisfied by user"
        if payload.status in {"waived", "not_applicable"}:
            requirement.satisfied_by = f"manual: {payload.status.replace('_', ' ')}"
    if payload.satisfied_by is not None:
        requirement.satisfied_by = payload.satisfied_by
    db.commit()
    db.refresh(requirement)
    return requirement


@router.patch("/generated/{generated_id}", response_model=GeneratedDocumentOut)
def update_generated(generated_id: int, payload: GeneratedUpdate, db: Session = Depends(get_db)):
    record = db.get(GeneratedDocument, generated_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Generated document not found")
    if payload.status:
        record.status = payload.status
    db.commit()
    db.refresh(record)
    return record


@router.get("/generated/{generated_id}/download")
def download_generated(generated_id: int, db: Session = Depends(get_db)):
    record = db.get(GeneratedDocument, generated_id)
    if record is None or not record.stored_path:
        raise HTTPException(status_code=404, detail="Document not found")
    path = absolute_from_data(record.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(path, filename=record.filename or path.name)


@router.get("/documents/{document_id}/download")
def download_tender_document(document_id: int, db: Session = Depends(get_db)):
    record = db.get(TenderDocument, document_id)
    if record is None or not record.stored_path:
        raise HTTPException(status_code=404, detail="Document not found")
    path = Path(record.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(path, filename=record.filename)


@router.get("/{tender_id}/events", response_model=list[EventOut])
def events(tender_id: int, db: Session = Depends(get_db)):
    return (
        db.query(TenderEvent)
        .filter(TenderEvent.tender_id == tender_id)
        .order_by(TenderEvent.id.desc())
        .limit(50)
        .all()
    )


@router.delete("/{tender_id}")
def delete_tender(tender_id: int, db: Session = Depends(get_db)):
    tender = _get(db, tender_id)
    db.delete(tender)
    db.commit()
    return {"ok": True}
