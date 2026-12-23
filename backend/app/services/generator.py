"""Renders the tender document pack from Jinja templates into Markdown + DOCX."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..models import Company, GeneratedDocument, Tender
from ..paths import app_root
from .storage import generated_path, relative_to_data

TEMPLATE_DIR = app_root() / "templates"

PLACEHOLDER = re.compile(r"\[\[NEEDS INPUT: ([^\]]+)\]\]")
BOLD = re.compile(r"\*\*(.+?)\*\*")


@dataclass
class TemplateSpec:
    kind: str
    name: str
    template: str
    requires: tuple[str, ...] = ()
    always: bool = False


SPECS: list[TemplateSpec] = [
    TemplateSpec("cover_letter", "Bid Cover Letter", "bid_cover_letter.md.j2", always=True),
    TemplateSpec("submission_index", "Submission Index & Checklist", "submission_index.md.j2", always=True),
    TemplateSpec("company_profile", "Company Profile & Experience", "company_profile.md.j2", always=True),
    TemplateSpec("technical_compliance", "Technical Compliance Statement", "technical_compliance.md.j2", ("technical_bid", "bis_certificate", "oem_authorization")),
    TemplateSpec("price_bid", "Price Bid Worksheet", "price_bid.md.j2", ("price_bid",)),
    TemplateSpec("declaration", "Bidder Declaration", "declaration.md.j2", ("non_blacklisting", "affidavit", "local_content")),
    TemplateSpec("mse_emd_exemption", "MSE / EMD Exemption Declaration", "mse_emd_exemption.md.j2", ("emd_exemption", "udyam_registration")),
]

env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(disabled_extensions=("j2",)),
    trim_blocks=True,
    lstrip_blocks=True,
)

TEMPLATE_CACHE: dict[str, object] = {}


def _template(name: str):
    if name not in TEMPLATE_CACHE:
        TEMPLATE_CACHE[name] = env.get_template(name)
    return TEMPLATE_CACHE[name]


def _need(value, label: str) -> str:
    if value is None or value == "" or value == {} or value == []:
        return f"[[NEEDS INPUT: {label}]]"
    return str(value)


def build_context(tender: Tender, company: Company) -> dict:
    requirements = sorted(tender.requirements, key=lambda r: (r.sort_order, r.id or 0))
    return {
        "tender": tender,
        "company": company,
        "requirements": requirements,
        "today": date.today().strftime("%d %b %Y"),
        "need": _need,
        "turnover_latest": max(company.annual_turnover.values()) if company.annual_turnover else None,
        "bank": company.bank_details or {},
    }


def applicable_specs(tender: Tender, force_all: bool = False) -> list[TemplateSpec]:
    codes = {r.code for r in tender.requirements}
    selected = []
    for spec in SPECS:
        if force_all or spec.always or (spec.requires and codes.intersection(spec.requires)):
            selected.append(spec)
    return selected


def generate_documents(
    db,
    tender: Tender,
    company: Company,
    force_all: bool = False,
) -> list[GeneratedDocument]:
    context = build_context(tender, company)
    produced: list[GeneratedDocument] = []

    for spec in applicable_specs(tender, force_all):
        markdown = _template(spec.template).render(**context)
        stem = f"tender{tender.id}_{spec.kind}"
        md_path = generated_path(stem + ".md")
        md_path.write_text(markdown, encoding="utf-8")
        docx_path = generated_path(stem + ".docx")
        markdown_to_docx(markdown, docx_path, title=spec.name)

        existing = (
            db.query(GeneratedDocument)
            .filter(GeneratedDocument.tender_id == tender.id, GeneratedDocument.kind == spec.kind)
            .order_by(GeneratedDocument.id.desc())
            .first()
        )
        if existing and existing.status != "draft":
            produced.append(existing)
            continue
        if existing is None:
            record = GeneratedDocument(
                tender_id=tender.id,
                name=spec.name,
                kind=spec.kind,
                filename=docx_path.name,
                stored_path=relative_to_data(docx_path),
                format="docx",
                content=markdown,
                status="draft",
            )
            db.add(record)
        else:
            record = existing
            record.content = markdown
            record.filename = docx_path.name
            record.stored_path = relative_to_data(docx_path)
            record.format = "docx"
            db.add(record)
        produced.append(record)

    db.commit()
    return produced


# ---------------------------------------------------------------------------
# Markdown -> DOCX
# ---------------------------------------------------------------------------
def _add_runs(paragraph, text: str) -> None:
    position = 0
    pattern = re.compile(r"\*\*(.+?)\*\*|(\[\[NEEDS INPUT: [^\]]+\]\])")
    for match in pattern.finditer(text):
        if match.start() > position:
            paragraph.add_run(text[position : match.start()])
        if match.group(1) is not None:
            run = paragraph.add_run(match.group(1))
            run.bold = True
        else:
            run = paragraph.add_run(match.group(2))
            from docx.enum.text import WD_COLOR_INDEX

            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        position = match.end()
    if position < len(text):
        paragraph.add_run(text[position:])


def markdown_to_docx(markdown: str, path: Path, title: str = "") -> Path:
    import docx
    from docx.shared import Pt

    document = docx.Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("|"):
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            _add_table(document, table_lines)
            continue

        if stripped.startswith("```"):
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                paragraph = document.add_paragraph()
                run = paragraph.add_run(lines[index])
                run.font.name = "Consolas"
                index += 1
        elif stripped.startswith("### "):
            document.add_heading(stripped[4:], level=3)
        elif stripped.startswith("## "):
            document.add_heading(stripped[3:], level=2)
        elif stripped.startswith("# "):
            document.add_heading(stripped[2:], level=1)
        elif stripped.startswith("> "):
            paragraph = document.add_paragraph()
            run = paragraph.add_run(stripped[2:])
            run.italic = True
        elif re.match(r"^[-*] ", stripped):
            paragraph = document.add_paragraph(style="List Bullet")
            _add_runs(paragraph, stripped[2:])
        elif re.match(r"^\d+\. ", stripped):
            paragraph = document.add_paragraph(style="List Number")
            _add_runs(paragraph, re.sub(r"^\d+\. ", "", stripped))
        elif stripped == "":
            pass
        else:
            paragraph = document.add_paragraph()
            _add_runs(paragraph, stripped)
        index += 1

    if not document.paragraphs and title:
        document.add_heading(title, level=1)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))
    return path


def _add_table(document, table_lines: list[str]) -> None:
    rows = []
    for line in table_lines:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells if cell):
            continue
        rows.append(cells)
    if not rows:
        return
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    table.style = "Table Grid"
    for row_index, row in enumerate(rows):
        for column_index in range(columns):
            cell = table.cell(row_index, column_index)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            text = row[column_index] if column_index < len(row) else ""
            _add_runs(paragraph, text)
            if row_index == 0:
                for run in paragraph.runs:
                    run.bold = True
