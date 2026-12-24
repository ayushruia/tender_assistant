"""The tender assistant: an opencode-style chat that guides the bidder.

Two modes:
* LLM mode (when an AI provider is configured, including keyless free
  providers): the model can call tools that read and update the tender
  workspace.
* Guided mode (no provider): a deterministic advisor that inspects the tender
  and the company profile and asks for the next missing document or detail.
"""
from __future__ import annotations

import json
import re
from typing import Any

from ..models import ChatMessage, ChatSession, Company, Tender
from . import generator
from .checklist import evaluate_tender, requirement_counts
from .company import completeness, missing_items, profile_snapshot, upsert_fact
from .llm import LLMError, llm

MAX_HISTORY = 16

COMPANY_FIELDS = [
    "name",
    "legal_name",
    "gstin",
    "pan",
    "cin",
    "udyam",
    "msme_category",
    "address",
    "city",
    "state",
    "pincode",
    "email",
    "phone",
    "website",
    "employees",
    "authorised_signatory",
    "signatory_designation",
]


# ---------------------------------------------------------------------------
# Tools available to the LLM
# ---------------------------------------------------------------------------
TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "tender_overview",
            "description": "Get the tender's title, buyer, dates, EMD, fee, summary and requirement counts.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_requirements",
            "description": "List tender requirements with status, guidance and supporting evidence.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "description": "Optional filter: missing, in_progress, satisfied, pending"}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "company_gaps",
            "description": "List missing company profile fields and documents that the portal still needs.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "company_profile",
            "description": "Read the stored company profile, facts, uploaded documents and completeness score.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_bid_documents",
            "description": "Search the text of the uploaded tender documents and return matching snippets.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_document_pack",
            "description": "Generate (or refresh) the tender documents for the company, e.g. cover letter, declarations, compliance sheet.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_generated_documents",
            "description": "List documents already generated for this tender with their status.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_company_field",
            "description": "Save one company profile field after the user provides it (e.g. gstin, pan, authorised_signatory, address, email).",
            "parameters": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "enum": COMPANY_FIELDS},
                    "value": {"type": "string"},
                },
                "required": ["field", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_company_fact",
            "description": "Store a reusable company fact: ISO certificate, bank details, a past experience project, OEM status, startup certificate, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "snake_case key, e.g. iso_9001 or experience_nic_laptops"},
                    "value": {"type": "string"},
                    "label": {"type": "string"},
                    "category": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_requirement_status",
            "description": "Update a tender requirement's status after checking it with the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "requirement_id": {"type": "integer"},
                    "status": {
                        "type": "string",
                        "enum": ["missing", "pending", "in_progress", "satisfied", "waived", "not_applicable"],
                    },
                },
                "required": ["requirement_id", "status"],
            },
        },
    },
]


class ToolBox:
    def __init__(self, db, tender: Tender | None, company: Company) -> None:
        self.db = db
        self.tender = tender
        self.company = company

    def call(self, name: str, arguments: dict) -> Any:
        handler = getattr(self, name, None)
        if handler is None:
            return {"error": f"Unknown tool {name}"}
        return handler(**arguments)

    def tender_overview(self) -> dict:
        if not self.tender:
            return {"error": "No tender is attached to this conversation."}
        counts = requirement_counts(self.tender)
        return {
            "id": self.tender.id,
            "external_id": self.tender.external_id,
            "title": self.tender.title,
            "buyer": self.tender.buyer,
            "department": self.tender.department,
            "closing_at": self.tender.closing_at.isoformat() if self.tender.closing_at else None,
            "emd": self.tender.emd,
            "tender_fee": self.tender.tender_fee,
            "estimated_value": self.tender.estimated_value,
            "status": self.tender.status,
            "summary": self.tender.summary,
            "requirement_counts": counts,
        }

    def list_requirements(self, status: str = "") -> list[dict]:
        if not self.tender:
            return []
        return [
            {
                "id": r.id,
                "title": r.title,
                "category": r.category,
                "mandatory": r.mandatory,
                "status": r.status,
                "guidance": r.guidance,
                "satisfied_by": r.satisfied_by,
            }
            for r in self.tender.requirements
            if not status or r.status == status
        ]

    def company_gaps(self) -> dict:
        return {
            "completeness": completeness(self.company).score,
            "missing": missing_items(self.company),
        }

    def company_profile(self) -> dict:
        return profile_snapshot(self.company)

    def search_bid_documents(self, query: str) -> list[dict]:
        if not self.tender:
            return []
        needle = query.lower()
        hits = []
        for document in self.tender.documents:
            text = document.text or ""
            position = text.lower().find(needle)
            if position == -1:
                continue
            snippet = " ".join(text[max(0, position - 200) : position + 300].split())
            hits.append({"document": document.filename, "snippet": snippet})
            if len(hits) >= 8:
                break
        return hits

    def generate_document_pack(self) -> dict:
        if not self.tender:
            return {"error": "No tender attached."}
        produced = generator.generate_documents(self.db, self.tender, self.company)
        self.db.refresh(self.tender)
        return {"generated": [{"id": d.id, "name": d.name, "status": d.status} for d in produced]}

    def list_generated_documents(self) -> list[dict]:
        if not self.tender:
            return []
        return [
            {"id": d.id, "name": d.name, "kind": d.kind, "status": d.status, "format": d.format}
            for d in self.tender.generated_documents
        ]

    def update_company_field(self, field: str, value: str) -> dict:
        if field not in COMPANY_FIELDS:
            return {"error": f"{field} is not an editable company field"}
        try:
            setattr(self.company, field, int(value) if field == "employees" and value else value)
        except ValueError:
            return {"error": "employees must be a number"}
        self.db.commit()
        if self.tender:
            evaluate_tender(self.db, self.tender, self.company)
        return {"saved": field, "value": value}

    def save_company_fact(self, key: str, value: str, label: str = "", category: str = "general") -> dict:
        upsert_fact(self.db, self.company, key=key, value=value, label=label, category=category)
        self.db.commit()
        if self.tender:
            evaluate_tender(self.db, self.tender, self.company)
        return {"saved": key, "value": value}

    def set_requirement_status(self, requirement_id: int, status: str) -> dict:
        if not self.tender:
            return {"error": "No tender in this conversation"}
        allowed = {"missing", "pending", "in_progress", "satisfied", "waived", "not_applicable"}
        if status not in allowed:
            return {"error": f"status must be one of {sorted(allowed)}"}
        requirement = next((r for r in self.tender.requirements if r.id == requirement_id), None)
        if requirement is None:
            return {"error": f"No requirement with id {requirement_id}"}
        requirement.status = status
        requirement.satisfied_by = f"manual: set by the assistant to {status}"
        self.db.commit()
        return {"requirement": requirement.title, "status": status}


# ---------------------------------------------------------------------------
# Prompting
# ---------------------------------------------------------------------------
def _system_prompt(tender: Tender | None, company: Company) -> str:
    lines = [
        "You are TenderDesk Assistant, an expert Indian government-procurement consultant "
        "inside a tender submission portal. You help a bidder prepare a GeM / government tender submission.",
        "",
        "Rules:",
        "- Use the tools to inspect the workspace. Never invent tender requirements, dates or amounts.",
        "- Guide the user step by step: what to read, which document to prepare, how to fill it, where to upload it.",
        "- Proactively ask for missing information or documents, one thing at a time. Prefer asking over assuming.",
        "- When the user gives you a company detail, certificate or experience, SAVE it with update_company_field or save_company_fact, then confirm what you saved.",
        "- When company data is missing, say exactly which field or document is needed and why.",
        "- Keep answers concise and practical. Use short markdown lists. Amounts in INR.",
        "- You are not the buyer and cannot submit the bid; the user signs and uploads it on GeM.",
        "",
        f"Company: {company.name} (completeness {completeness(company).score}%).",
    ]
    if tender:
        lines.append(
            f"Tender: {tender.title} [{tender.external_id}] buyer={tender.buyer or 'unknown'} "
            f"closing={tender.closing_at or 'unknown'} EMD={tender.emd} status={tender.status}"
        )
    else:
        lines.append("No tender is selected in this conversation.")
    return "\n".join(lines)


def _history(db, session: ChatSession) -> list[dict]:
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.desc())
        .limit(MAX_HISTORY)
        .all()
    )
    result = []
    for message in reversed(messages):
        if message.role in {"user", "assistant"}:
            result.append({"role": message.role, "content": message.content})
    return result


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------
def create_session(db, tender_id: int | None = None, title: str = "Tender assistant") -> ChatSession:
    session = ChatSession(tender_id=tender_id, title=title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_tender(db, session: ChatSession) -> Tender | None:
    return db.get(Tender, session.tender_id) if session.tender_id else None


def post_message(db, session: ChatSession, content: str, company: Company) -> ChatMessage:
    tender = get_tender(db, session)
    llm.load_from_db(db)
    user_message = ChatMessage(session_id=session.id, role="user", content=content)
    db.add(user_message)
    db.commit()

    meta: dict[str, Any] = {}
    reply = ""
    if llm.available:
        try:
            reply, meta = _llm_reply(db, tender, company, session, content)
        except LLMError as exc:
            meta = {"fallback": True, "reason": str(exc)}
            reply = _local_reply(db, tender, company, content)
    else:
        reply = _local_reply(db, tender, company, content)
        meta = {"mode": "guided"}

    assistant_message = ChatMessage(session_id=session.id, role="assistant", content=reply, meta=meta)
    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)
    return assistant_message


def _llm_reply(
    db, tender: Tender | None, company: Company, session: ChatSession, content: str
) -> tuple[str, dict]:
    toolbox = ToolBox(db, tender, company)
    messages: list[dict] = [{"role": "system", "content": _system_prompt(tender, company)}]
    messages += _history(db, session)
    messages.append({"role": "user", "content": content})

    tool_log: list[str] = []
    for _ in range(4):
        message = llm.chat(messages, tools=TOOL_SCHEMAS)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return message.get("content") or "", {"tools": tool_log}
        messages.append(
            {
                "role": "assistant",
                "content": message.get("content") or "",
                "tool_calls": tool_calls,
            }
        )
        for call in tool_calls:
            name = call["function"]["name"]
            try:
                arguments = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            result = toolbox.call(name, arguments)
            tool_log.append(name)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "content": json.dumps(result, default=str)[:6000],
                }
            )
    return "I gathered the workspace details but could not finish the answer. Try asking a narrower question.", {
        "tools": tool_log
    }


# ---------------------------------------------------------------------------
# Guided fallback advisor
# ---------------------------------------------------------------------------
def _capture_company_details(db, company: Company, content: str) -> list[str]:
    """Guided-mode helper: save details the user states explicitly (GSTIN, PAN, ...)."""
    patterns = [
        ("gstin", r"gstin[^A-Z0-9]{0,12}([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9][A-Z][A-Z0-9])"),
        ("pan", r"\bpan\b[^A-Z0-9]{0,12}([A-Z]{5}[0-9]{4}[A-Z])"),
        ("udyam", r"udyam[^A-Z0-9]{0,15}([A-Z]{2,6}-[A-Z]{2}-\d{2}-\d{7})"),
        ("email", r"e-?mail[^\w@]{0,15}([\w.+-]+@[\w-]+\.[\w.]+)"),
        ("phone", r"(?:phone|mobile|contact)[^\d+]{0,12}(\+?\d[\d\s-]{8,14}\d)"),
    ]
    saved = []
    for field, pattern in patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            setattr(company, field, match.group(1).strip())
            saved.append(field)
    if saved:
        db.commit()
    return saved


def _local_reply(db, tender: Tender | None, company: Company, content: str) -> str:
    captured = _capture_company_details(db, company, content)
    text = content.lower()
    profile = completeness(company)
    gaps = missing_items(company)

    def company_line() -> str:
        return f"Company profile is **{profile.score}% complete**."

    def next_gap() -> str:
        if not gaps:
            return "Your company profile is complete - nice."
        return f"The next thing I need from you: **{gaps[0]}**."

    if captured:
        return (
            f"Saved to your company profile: **{', '.join(captured)}**.\n\n"
            f"{company_line()}\n\n"
            f"{next_gap()}\n\n"
            "You can also send turnover figures, experience details, ISO/bank information - "
            "or configure a free AI provider in AI settings for a fully conversational assistant."
        )

    if not tender:
        return (
            f"{company_line()}\n\n"
            f"{next_gap()}\n\n"
            "You can also open a tender from the Tenders tab and I will walk you through its documents, "
            "requirements and submission pack."
        )

    counts = requirement_counts(tender)
    missing = [r for r in tender.requirements if r.status in {"missing", "pending"}]
    in_progress = [r for r in tender.requirements if r.status == "in_progress"]
    satisfied = counts.get("satisfied", 0)

    if any(word in text for word in ("hello", "hi ", "help", "what can you do")) or len(text) < 4:
        return (
            f"I'm your tender assistant for **{tender.title or tender.external_id}**.\n\n"
            f"- Requirements extracted: **{len(tender.requirements)}** ({satisfied} satisfied, {len(missing)} missing)\n"
            f"- {company_line()}\n\n"
            "I can: summarise the bid document, tell you which documents are still missing, check your company "
            "profile against the eligibility criteria, generate the submission pack, and explain EMD / MSE "
            "exemptions.\n\n"
            f"{next_gap()} Want me to start with the documents that are still missing?"
        )

    if any(word in text for word in ("missing", "document", "checklist", "need", "required", "what do i")):
        if not missing:
            return (
                "All extracted requirements are satisfied or in progress. "
                "Re-check the bid document for annexures that were not machine-readable, then generate the pack.\n\n"
                f"{next_gap()}"
            )
        lines = [f"Still missing for **{tender.external_id or tender.title}**:"]
        for requirement in missing[:6]:
            lines.append(f"- **{requirement.title}** - {requirement.guidance or 'Prepare and attach it.'}")
        lines.append("")
        lines.append(f"Start with: **{missing[0].title}**. {missing[0].guidance}")
        lines.append("")
        lines.append("If you upload it in Company -> Documents, I will re-check the checklist automatically.")
        return "\n".join(lines)

    if any(word in text for word in ("profile", "company", "gst", "pan", "turnover", "experience")):
        details = [f"- {item}" for item in gaps[:8]] or ["- Nothing missing."]
        return (
            f"{company_line()}\n\n"
            "Missing company details / documents:\n"
            + "\n".join(details)
            + "\n\n"
            + next_gap()
            + " You can fill it in the Company tab - I'll use it in every generated document."
        )

    if any(word in text for word in ("price", "pricing", "boq", "rate", "cost", "quote")):
        value = tender.estimated_value
        band = (
            f"a competitive band would be roughly ₹{value * 0.88:,.0f} to ₹{value * 0.96:,.0f}"
            if value
            else "I don't have the estimated value yet"
        )
        return (
            f"Pricing guidance for **{tender.external_id}**: {band}.\n\n"
            "- Quote on the GeM BOQ itself; the portal's price worksheet is only a working copy.\n"
            "- Never change quantities or item descriptions - GeM treats that as a non-responsive bid.\n"
            "- Factor in GST, freight, installation and the 30-90 day payment cycle.\n"
            "- If you are an MSE, mention the EMD exemption only where the bid allows it.\n\n"
            "Open the Insights tab for the full pricing and competition preview.\n\n"
            f"{next_gap()}"
        )

    if any(word in text for word in ("emd", "security", "fee", "exempt", "msme", "udyam")):
        emd = f"₹{tender.emd:,.0f}" if tender.emd is not None else "not detected yet"
        return (
            f"EMD for this bid: **{emd}**. Tender fee: "
            f"**{f'₹{tender.tender_fee:,.0f}' if tender.tender_fee is not None else 'not detected'}**.\n\n"
            "- EMD can be paid online on GeM, by FDR or bank guarantee as the bid allows.\n"
            "- MSEs / recognised startups can claim exemption **only if the bid document permits it**.\n"
            "- Keep the Udyam certificate handy - I can generate an exemption declaration once it is uploaded.\n\n"
            f"{next_gap()}"
        )

    if any(word in text for word in ("generate", "pack", "prepare", "draft")):
        produced = generator.generate_documents(db, tender, company)
        names = ", ".join(d.name for d in produced) or "nothing (no requirements yet)"
        return (
            f"Generated: {names}.\n\n"
            "Open the Documents tab to download the DOCX files, fill the highlighted "
            "`NEEDS INPUT` fields, then mark them signed after your signature.\n\n"
            f"{next_gap()}"
        )

    if any(word in text for word in ("status", "summary", "overview", "where")):
        return (
            f"**{tender.title or tender.external_id}**\n\n"
            f"- Buyer: {tender.buyer or 'unknown'}\n"
            f"- Closing: {tender.closing_at or 'unknown'}\n"
            f"- EMD: {tender.emd if tender.emd is not None else 'unknown'}\n"
            f"- Requirements: {len(tender.requirements)} ({satisfied} satisfied, {len(missing)} missing, {len(in_progress)} in progress)\n"
            f"- {company_line()}\n\n"
            f"{next_gap()}"
        )

    # Default: nudge towards the next concrete action.
    return (
        f"Here's where things stand on **{tender.external_id or tender.title}**: "
        f"{satisfied} of {len(tender.requirements)} requirements satisfied, {len(missing)} still missing.\n\n"
        f"{next_gap()}\n\n"
        "I can also explain any requirement, draft a document, or review your company profile - just ask."
    )
