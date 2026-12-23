"""Company profile completeness and reusable fact helpers."""
from __future__ import annotations

from ..models import Company, CompanyDocument, CompanyFact
from ..schemas import CompletenessField, CompletenessOut

REQUIRED_FIELDS: list[tuple[str, str, str]] = [
    ("name", "Trade name", "Your company's display name."),
    ("legal_name", "Legal name", "Exactly as on GST / PAN."),
    ("gstin", "GSTIN", "15-digit GST number."),
    ("pan", "PAN", "10-character PAN of the firm."),
    ("address", "Registered address", "As on your GST certificate."),
    ("city", "City", ""),
    ("state", "State", ""),
    ("pincode", "PIN code", ""),
    ("email", "Email", "Official bid contact email."),
    ("phone", "Phone", "Bid contact number."),
    ("authorised_signatory", "Authorised signatory", "Person who signs the bid."),
    ("signatory_designation", "Signatory designation", "e.g. Director / Proprietor."),
]

REQUIRED_DOCUMENTS: list[tuple[str, str, str]] = [
    ("gst_certificate", "GST certificate", "Upload the GST registration certificate."),
    ("pan_card", "PAN card", "Upload the firm's PAN card."),
    ("udyam_certificate", "Udyam / MSME certificate", "Enables MSE exemptions where allowed."),
    ("bank_details", "Bank details / cancelled cheque", "Needed for EMD refunds and payments."),
    ("turnover_certificate", "Turnover certificate", "CA certificate or audited balance sheets."),
    ("experience_letters", "Experience certificates", "Work orders / completion certificates."),
]


def fact_map(company: Company) -> dict[str, CompanyFact]:
    return {fact.key: fact for fact in company.facts}


def doc_kinds(company: Company) -> set[str]:
    return {doc.kind for doc in company.documents}


def completeness(company: Company) -> CompletenessOut:
    fields: list[CompletenessField] = []
    present = 0
    for key, label, hint in REQUIRED_FIELDS:
        value = getattr(company, key, None)
        ok = bool(value) if not isinstance(value, (dict, list)) else bool(value)
        present += int(ok)
        fields.append(
            CompletenessField(key=key, label=label, status="present" if ok else "missing", hint=hint)
        )

    kinds = doc_kinds(company)
    documents: list[CompletenessField] = []
    for kind, label, hint in REQUIRED_DOCUMENTS:
        ok = kind in kinds
        present += int(ok)
        documents.append(
            CompletenessField(key=kind, label=label, status="present" if ok else "missing", hint=hint)
        )

    total = len(REQUIRED_FIELDS) + len(REQUIRED_DOCUMENTS)
    return CompletenessOut(
        score=round(100 * present / total) if total else 0,
        fields=fields,
        documents=documents,
    )


def missing_items(company: Company) -> list[str]:
    result = [f.label for f in completeness(company).fields if f.status == "missing"]
    result += [d.label for d in completeness(company).documents if d.status == "missing"]
    return result


def upsert_fact(
    db,
    company: Company,
    key: str,
    value: str,
    label: str = "",
    category: str = "general",
    source: str = "manual",
    verified: bool = False,
) -> CompanyFact:
    existing = next((f for f in company.facts if f.key == key), None)
    if existing:
        existing.value = value
        existing.label = label or existing.label
        existing.category = category or existing.category
        existing.source = source
        existing.verified = verified
        db.add(existing)
        return existing
    fact = CompanyFact(
        company_id=company.id,
        key=key,
        label=label or key.replace("_", " ").title(),
        value=value,
        category=category,
        source=source,
        verified=verified,
    )
    db.add(fact)
    company.facts.append(fact)
    return fact


def get_or_create_company(db) -> Company:
    company = db.query(Company).order_by(Company.id).first()
    if company is None:
        company = Company(name="My Company", legal_name="")
        db.add(company)
        db.commit()
        db.refresh(company)
    return company


def profile_snapshot(company: Company) -> dict:
    facts = {f.key: f.value for f in company.facts if f.value}
    docs = [{"kind": d.kind, "filename": d.filename} for d in company.documents]
    return {
        "name": company.name,
        "legal_name": company.legal_name,
        "gstin": company.gstin,
        "pan": company.pan,
        "city": company.city,
        "state": company.state,
        "email": company.email,
        "authorised_signatory": company.authorised_signatory,
        "annual_turnover": company.annual_turnover,
        "facts": facts,
        "documents": docs,
        "completeness": completeness(company).score,
    }
