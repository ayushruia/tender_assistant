"""Matches tender requirements against the company's documents, facts and generated forms."""
from __future__ import annotations

from ..models import Company, Requirement, Tender
from .company import doc_kinds, fact_map

# requirement code -> (company document kinds, company fact keys/prefixes)
SATISFIERS: dict[str, tuple[list[str], list[str]]] = {
    "gst_registration": (["gst_certificate"], ["gstin"]),
    "pan_card": (["pan_card"], ["pan"]),
    "udyam_registration": (["udyam_certificate"], ["udyam", "msme_category"]),
    "turnover": (["turnover_certificate"], ["annual_turnover"]),
    "experience": (["experience_letters"], ["experience"]),
    "iso_certificate": (["iso_certificate"], ["iso"]),
    "oem_authorization": (["oem_authorization"], ["oem"]),
    "bis_certificate": (["bis_license"], ["bis"]),
    "emd_exemption": (["udyam_certificate"], ["msme_category", "udyam"]),
    "bank_guarantee": (["bank_details"], ["bank_details"]),
    "startup": (["startup_certificate"], ["startup"]),
    "non_blacklisting": ([], ["non_blacklisting"]),
    "local_content": ([], ["local_content"]),
}

MANUAL_STATUSES = {"waived", "not_applicable", "satisfied"}


def evaluate_tender(db, tender: Tender, company: Company) -> list[Requirement]:
    kinds = doc_kinds(company)
    facts = fact_map(company)
    generated_by_req: dict[int, list] = {}
    for generated in tender.generated_documents:
        if generated.requirement_id:
            generated_by_req.setdefault(generated.requirement_id, []).append(generated)

    for requirement in tender.requirements:
        if requirement.status in MANUAL_STATUSES and requirement.satisfied_by.startswith("manual"):
            continue

        doc_kinds_needed, fact_keys = SATISFIERS.get(requirement.code, ([], []))
        matched_docs = [k for k in doc_kinds_needed if k in kinds]
        matched_facts = []
        for key in fact_keys:
            if key == "experience":
                if any(f.key.startswith("experience") and f.value for f in company.facts):
                    matched_facts.append("experience")
            elif key == "annual_turnover":
                if company.annual_turnover:
                    matched_facts.append(key)
            elif key in facts and facts[key].value:
                matched_facts.append(key)
            elif getattr(company, key, None):
                matched_facts.append(key)

        generated = generated_by_req.get(requirement.id, [])
        signed = [g for g in generated if g.status in {"signed", "uploaded", "approved"}]

        if signed or matched_docs:
            requirement.status = "satisfied"
            parts = [f"document: {k}" for k in matched_docs] + [f"fact: {k}" for k in matched_facts]
            if signed:
                parts.append(f"generated: {signed[0].name}")
            requirement.satisfied_by = ", ".join(parts) or "manual"
        elif matched_facts and requirement.category in {"eligibility", "financial"}:
            requirement.status = "satisfied"
            requirement.satisfied_by = ", ".join(f"fact: {k}" for k in matched_facts)
        elif generated:
            requirement.status = "in_progress"
            requirement.satisfied_by = f"generated draft: {generated[-1].name}"
        else:
            requirement.status = "missing"
            requirement.satisfied_by = ""

    db.commit()
    return tender.requirements


def requirement_counts(tender: Tender) -> dict[str, int]:
    counts: dict[str, int] = {}
    for requirement in tender.requirements:
        counts[requirement.status] = counts.get(requirement.status, 0) + 1
    return counts


def reevaluate_open_tenders(db, company) -> None:
    """Refresh requirement matching after the company profile changes."""
    tenders = db.query(Tender).filter(Tender.status != "closed").all()
    for tender in tenders:
        if tender.requirements:
            evaluate_tender(db, tender, company)
