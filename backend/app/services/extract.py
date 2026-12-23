"""Text extraction from tender documents (PDF, DOCX, text) and requirement analysis."""
from __future__ import annotations

import io
import json
import re
from datetime import datetime
from pathlib import Path

from ..models import Requirement, Tender, TenderDocument, TenderEvent
from . import llm as llm_service

PAGE_MARKER = re.compile(r"^--- page (\d+) ---$", re.MULTILINE)


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------
def extract_text(path: Path | str, mime: str = "") -> tuple[str, int]:
    """Return (text, page_count) for a document."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf" or mime == "application/pdf":
        return _extract_pdf(path)
    if suffix == ".docx":
        return _extract_docx(path), 0
    if suffix in {".txt", ".md", ".csv", ".json", ".html", ".htm", ".xml"}:
        return path.read_text(encoding="utf-8", errors="replace"), 0
    # Unknown type: try utf-8, otherwise give up gracefully.
    try:
        return path.read_text(encoding="utf-8"), 0
    except UnicodeDecodeError:
        return "", 0


def _extract_pdf(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    chunks: list[str] = []
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # pragma: no cover - malformed PDFs
            text = ""
        chunks.append(f"--- page {number} ---\n{text.strip()}")
    return "\n\n".join(chunks), len(reader.pages)


def _extract_docx(path: Path) -> str:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def page_of_offset(text: str, offset: int) -> int | None:
    page = None
    for match in PAGE_MARKER.finditer(text):
        if match.start() > offset:
            break
        page = int(match.group(1))
    return page


def quote_for(text: str, start: int, end: int, radius: int = 160) -> str:
    lo = max(0, start - radius)
    hi = min(len(text), end + radius)
    snippet = " ".join(text[lo:hi].split())
    return snippet[:480]


# ---------------------------------------------------------------------------
# Heuristic requirement catalog
# ---------------------------------------------------------------------------
class Rule:
    def __init__(
        self,
        code: str,
        title: str,
        category: str,
        pattern: str,
        guidance: str,
        mandatory: bool = True,
    ) -> None:
        self.code = code
        self.title = title
        self.category = category
        self.pattern = re.compile(pattern, re.IGNORECASE)
        self.guidance = guidance
        self.mandatory = mandatory


RULES: list[Rule] = [
    Rule(
        "gst_registration", "GST registration certificate", "document",
        r"GST(?:IN)?\b[^\n]{0,80}(?:registration|certificate)|Goods and Services Tax[^\n]{0,60}(?:certificate|registration)",
        "Upload your GST registration certificate. Make sure the GSTIN on the certificate matches the GSTIN in your company profile.",
    ),
    Rule(
        "pan_card", "PAN card of the firm", "document",
        r"\bPAN\b[^\n]{0,60}(?:card|certificate|number)|Permanent Account Number",
        "Upload the PAN card of the firm. The name on the PAN must match the bidder's legal name.",
    ),
    Rule(
        "udyam_registration", "Udyam / MSME registration", "document",
        r"Udyam|MSME[^\n]{0,40}(?:registration|certificate)|MSE[^\n]{0,30}certificate",
        "Upload your Udyam (MSME) certificate. MSE bidders may also claim EMD and tender-fee exemptions where the tender allows it.",
    ),
    Rule(
        "turnover", "Minimum average annual turnover", "eligibility",
        r"(?:average annual turnover|annual turnover|turnover of)",
        "Provide the turnover requirement value and support it with audited financial statements or a CA certificate. Update the annual turnover figures in your company profile.",
    ),
    Rule(
        "experience", "Prior experience / past performance", "eligibility",
        r"(?:experience of similar|similar works?|past performance|work order|completion certificate)",
        "Provide work orders / completion certificates for similar projects. Enter each project (client, value, year) as a company fact so the assistant can reuse it.",
    ),
    Rule(
        "iso_certificate", "ISO certification", "document",
        r"ISO\s*9001|ISO[^\n]{0,30}certif",
        "Upload your valid ISO certificate if you hold one, otherwise note it as not applicable and check whether it is mandatory.",
    ),
    Rule(
        "oem_authorization", "OEM / manufacturer authorisation", "document",
        r"\bOEM\b|manufacturer[^\n]{0,40}authoris|authorised dealer|authorization letter",
        "If you are a reseller, get the OEM authorisation letter (MAF) on the OEM's letterhead. If you are the OEM, upload your manufacturing licence.",
    ),
    Rule(
        "bis_certificate", "BIS / ISI certification", "document",
        r"\bBIS\b|ISI mark|Indian Standards",
        "Check the product specification for the required IS standard and upload the BIS licence covering it.",
    ),
    Rule(
        "emd", "Earnest Money Deposit (EMD)", "financial",
        r"\bEMD\b|Earnest Money Deposit|bid security",
        "Arrange the EMD via bank guarantee, FDR or online payment as allowed. MSE / startup exemptions apply only if the bid document permits.",
    ),
    Rule(
        "emd_exemption", "EMD / tender-fee exemption claim", "financial",
        r"(?:MSE|MSME|Udyam|startup)[^\n]{0,100}(?:exempt|exemption)|(?:exempt|exemption)[^\n]{0,100}(?:EMD|tender fee)",
        "If you are an MSE or recognised startup, attach the exemption declaration together with your Udyam / startup certificate.",
    ),
    Rule(
        "tender_fee", "Tender fee / bid document fee", "financial",
        r"tender fee|bid document fee|cost of bid document",
        "Pay the tender fee through the permitted channel and keep the receipt. Some categories are exempt, check the bid document.",
    ),
    Rule(
        "non_blacklisting", "Non-blacklisting / integrity declaration", "declaration",
        r"not blacklist|non-blacklist|debarred|integrity pact",
        "Sign the declaration that the firm is not blacklisted or debarred. This is usually a self-declaration on letterhead plus a notarised affidavit if demanded.",
    ),
    Rule(
        "bid_security_declaration", "Bid security declaration", "financial",
        r"bid security declaration",
        "Submit the bid security declaration form in the format given in the tender document.",
    ),
    Rule(
        "price_bid", "Price bid / BOQ", "form",
        r"price bid|financial bid|BOQ|Bill of Quantities|price schedule",
        "Fill the BOQ exactly as per the tender. Never change item descriptions or quantities; enter rates only in the designated cells.",
    ),
    Rule(
        "technical_bid", "Technical bid / compliance sheet", "form",
        r"technical bid|technical compliance|technical specification",
        "Prepare the technical compliance sheet, quoting clause by clause against the specification. Attach datasheets for each quoted product.",
    ),
    Rule(
        "bank_guarantee", "Performance bank guarantee", "financial",
        r"performance bank guarantee|e-?BG|bank guarantee",
        "A performance bank guarantee is normally required after award. Keep your bank's BG format and limits ready.",
    ),
    Rule(
        "affidavit", "Notarised affidavit", "declaration",
        r"affidavit|notari[sz]ed|notary",
        "Get the affidavit notarised with the exact wording from the tender annexure, on stamp paper of the required value.",
    ),
    Rule(
        "local_content",
        "Make in India / local content declaration",
        "declaration",
        r"local content|Make in India|preference to Make in India",
        "Declare the local content percentage and attach the CA certificate if required for the class of the bidder.",
    ),
    Rule(
        "startup",
        "Startup certificate / exemption",
        "document",
        r"\bstartup\b",
        "If you are a recognised startup, upload the DPIIT certificate and claim the exemptions offered in the tender.",
    ),
    Rule(
        "pre_bid_query", "Pre-bid query / clarification",
        "process",
        r"pre-?bid",
        "Note the pre-bid meeting date and submit queries before the deadline if anything in the bid document is ambiguous.",
        mandatory=False,
    ),
]

AMOUNT_PATTERNS = {
    "emd": [
        r"(?:EMD|Earnest Money Deposit|Bid Security)[^\d\n]{0,60}(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d+)?)",
    ],
    "tender_fee": [
        r"(?:Tender Fee|Bid Document Fee|Cost of Bid Document)[^\d\n]{0,60}(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d+)?)",
    ],
}


def _to_amount(raw: str) -> float | None:
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def _find_amount(text: str, keys: list[str]) -> float | None:
    for key in keys:
        for pattern in AMOUNT_PATTERNS.get(key, []):
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                amount = _to_amount(match.group(1))
                if amount is not None:
                    return amount
    return None


def _find_turnover(text: str) -> float | None:
    match = re.search(
        r"(?:average annual turnover|annual turnover)[^\d\n]{0,100}(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )
    return _to_amount(match.group(1)) if match else None


def _find_closing(text: str) -> datetime | None:
    patterns = [
        r"Bid Submission End Date[^\d\n]{0,40}(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?)",
        r"Bid End Date[^\d\n]{0,40}(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?)?)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            continue
        raw = match.group(1).strip().replace("/", "-").replace(".", "-")
        for fmt in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d-%m-%Y", "%d-%m-%y %H:%M", "%d-%m-%y"):
            try:
                return datetime.strptime(raw, fmt)
            except ValueError:
                continue
    return None


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def combined_text(tender: Tender) -> str:
    return "\n\n".join(
        f"===== {doc.filename} =====\n{doc.text}" for doc in tender.documents if doc.text
    )


def analyze_tender(db, tender: Tender) -> Tender:
    """Extract requirements from the tender's documents and refresh the summary."""
    text = combined_text(tender)
    if not text.strip():
        raise ValueError("No readable text found in the tender documents. Upload the bid document first.")

    # Detach any generated documents so requirements can be rebuilt safely.
    for generated in tender.generated_documents:
        generated.requirement_id = None
    db.query(Requirement).filter(Requirement.tender_id == tender.id).delete()
    db.flush()

    if llm_service.llm.available:
        try:
            requirements = _llm_requirements(text)
        except Exception:  # fall back to heuristics if the model fails
            requirements = _heuristic_requirements(text)
    else:
        requirements = _heuristic_requirements(text)

    seen: set[str] = set()
    for index, item in enumerate(requirements):
        if item["code"] in seen:
            continue
        seen.add(item["code"])
        db.add(
            Requirement(
                tender_id=tender.id,
                code=item["code"],
                title=item["title"],
                description=item.get("description", ""),
                category=item.get("category", "document"),
                mandatory=item.get("mandatory", True),
                source_quote=item.get("source_quote", ""),
                page=item.get("page"),
                guidance=item.get("guidance", ""),
                sort_order=index,
            )
        )

    parsed_emd = _find_amount(text, ["emd"])
    parsed_fee = _find_amount(text, ["tender_fee"])
    tender.emd = parsed_emd or tender.emd
    if parsed_fee and parsed_fee >= 100:  # ignore stray small numbers like tax percentages
        tender.tender_fee = parsed_fee
    # A date discovered on the GeM listing is more reliable than regexing the PDF.
    tender.closing_at = tender.closing_at or _find_closing(text)
    tender.status = "analyzed"
    tender.summary = build_summary(tender, len(requirements))
    db.add(TenderEvent(tender_id=tender.id, kind="analyzed", message=f"Extracted {len(requirements)} requirements."))
    db.commit()
    db.refresh(tender)
    return tender


def _heuristic_requirements(text: str) -> list[dict]:
    results: list[dict] = []
    for rule in RULES:
        match = rule.pattern.search(text)
        if not match:
            continue
        results.append(
            {
                "code": rule.code,
                "title": rule.title,
                "description": f"Detected in the tender document: {rule.title}.",
                "category": rule.category,
                "mandatory": rule.mandatory,
                "source_quote": quote_for(text, match.start(), match.end()),
                "page": page_of_offset(text, match.start()),
                "guidance": rule.guidance,
            }
        )

    # Generic line-level scan for annexures / forms the tender asks to fill.
    annexure_pattern = re.compile(
        r"^\s*(?:Annexure|Annex|Form|Proforma)[\s\-–:]*([A-Z0-9IVX]{1,6})?[^\n]{0,120}$",
        re.IGNORECASE | re.MULTILINE,
    )
    for index, match in enumerate(annexure_pattern.finditer(text)):
        if index >= 12:
            break
        line = " ".join(match.group(0).split())[:180]
        if len(line) < 12:
            continue
        results.append(
            {
                "code": f"annexure_{index + 1}",
                "title": line[:120],
                "description": "Annexure / form referenced by the tender document. Fill it as per the format given.",
                "category": "form",
                "mandatory": True,
                "source_quote": quote_for(text, match.start(), match.end()),
                "page": page_of_offset(text, match.start()),
                "guidance": "Open the referenced annexure in the bid document and fill it exactly in the prescribed format.",
            }
        )

    if not results:
        results.append(
            {
                "code": "read_bid_document",
                "title": "Read and comply with the bid document",
                "description": "No specific requirement patterns were detected. Review the bid document manually.",
                "category": "process",
                "mandatory": True,
                "source_quote": "",
                "page": None,
                "guidance": "Upload the complete bid document (including all annexures) and re-run the analysis.",
            }
        )
    return results


def _llm_requirements(text: str) -> list[dict]:
    truncated = text[:24000]
    prompt = (
        "You are a tender analyst. From the tender document text, extract every eligibility "
        "condition, required document, form, declaration and financial requirement the bidder "
        "must satisfy. Respond with a JSON array only. Each item: "
        '{"code": snake_case_id, "title": short title, "description": one sentence, '
        '"category": one of eligibility|document|financial|form|declaration|process, '
        '"mandatory": true|false, "source_quote": exact short quote, "guidance": practical instruction}.\n\n'
        f"TENDER TEXT:\n{truncated}"
    )
    content = llm_service.llm.complete([{"role": "user", "content": prompt}], max_tokens=2000)
    data = _parse_json_array(content)
    if not isinstance(data, list) or not data:
        raise ValueError("LLM returned no requirements")
    cleaned = []
    for item in data:
        if not isinstance(item, dict) or not item.get("code") or not item.get("title"):
            continue
        cleaned.append(
            {
                "code": str(item["code"])[:60],
                "title": str(item["title"])[:240],
                "description": str(item.get("description", "")),
                "category": str(item.get("category", "document")),
                "mandatory": bool(item.get("mandatory", True)),
                "source_quote": str(item.get("source_quote", ""))[:480],
                "page": None,
                "guidance": str(item.get("guidance", "")),
            }
        )
    if not cleaned:
        raise ValueError("LLM requirements were malformed")
    return cleaned


def _parse_json_array(content: str):
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```[a-zA-Z]*\n?", "", content)
        content = re.sub(r"\n?```$", "", content)
    start, end = content.find("["), content.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("No JSON array in LLM response")
    return json.loads(content[start : end + 1])


def build_summary(tender: Tender, requirement_count: int) -> str:
    bits = [f"{tender.title or 'Tender'}"]
    if tender.buyer:
        bits.append(f"Buyer: {tender.buyer}")
    if tender.closing_at:
        bits.append(f"Bid closes: {tender.closing_at:%d %b %Y, %H:%M}")
    if tender.emd is not None:
        bits.append(f"EMD: ₹{tender.emd:,.0f}")
    if tender.tender_fee is not None:
        bits.append(f"Tender fee: ₹{tender.tender_fee:,.0f}")
    bits.append(f"{requirement_count} requirements extracted")
    return " · ".join(bits)
