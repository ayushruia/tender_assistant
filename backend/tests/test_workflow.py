"""Checklist, generator and chat tests."""
from app.models import Company, CompanyDocument, GeneratedDocument, Requirement
from app.services import generator
from app.services.chat_agent import create_session, post_message
from app.services.checklist import evaluate_tender
from app.services.extract import analyze_tender
from app.services.storage import absolute_from_data

from .test_extract import make_tender


def make_company(db):
    company = Company(
        name="Demo Infotech",
        legal_name="Demo Infotech Pvt Ltd",
        gstin="07AABCS1429B1Z8",
        pan="AABCS1429B",
        address="1 Test Street",
        city="Delhi",
        state="Delhi",
        pincode="110001",
        email="bids@example.com",
        phone="9999999999",
        authorised_signatory="Ramesh Kumar",
        signatory_designation="Director",
        msme_category="Micro",
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    db.add(CompanyDocument(company_id=company.id, kind="gst_certificate", filename="gst.pdf", stored_path=""))
    db.add(CompanyDocument(company_id=company.id, kind="pan_card", filename="pan.pdf", stored_path=""))
    db.commit()
    return company


def test_checklist_marks_satisfied_and_missing(db):
    tender = make_tender(db)
    analyze_tender(db, tender)
    company = make_company(db)
    evaluate_tender(db, tender, company)

    by_code = {r.code: r for r in tender.requirements}
    assert by_code["gst_registration"].status == "satisfied"
    assert by_code["pan_card"].status == "satisfied"  # PAN from company field
    assert by_code["iso_certificate"].status == "missing"


def test_generator_creates_docx_and_markdown(db):
    tender = make_tender(db)
    analyze_tender(db, tender)
    company = make_company(db)
    evaluate_tender(db, tender, company)

    produced = generator.generate_documents(db, tender, company)
    assert produced
    kinds = {doc.kind for doc in produced}
    assert {"cover_letter", "submission_index", "technical_compliance"}.issubset(kinds)

    stored = db.query(GeneratedDocument).all()
    assert stored
    for record in stored:
        path = absolute_from_data(record.stored_path)
        assert path.exists() and path.suffix == ".docx"
    cover = next(doc for doc in stored if doc.kind == "cover_letter")
    assert "Demo Infotech" in cover.content
    assert "₹50,000" in cover.content  # EMD from the parsed bid document
    assert generator._need("", "signature") == "[[NEEDS INPUT: signature]]"


def test_guided_chat_replies_without_llm(db):
    tender = make_tender(db)
    analyze_tender(db, tender)
    company = make_company(db)
    evaluate_tender(db, tender, company)
    session = create_session(db, tender.id)

    message = post_message(db, session, "What documents are missing?", company)
    assert message.role == "assistant"
    assert message.content
    assert "missing" in message.content.lower() or "still" in message.content.lower()
    assert message.meta.get("mode") == "guided"


def test_guided_chat_captures_company_details(db):
    tender = make_tender(db)
    company = make_company(db)
    session = create_session(db, tender.id)

    message = post_message(db, session, "Please update my GSTIN 07AABCS1429B1Z8", company)
    db.refresh(company)
    assert company.gstin == "07AABCS1429B1Z8"
    assert "Saved" in message.content


def test_chat_tools_update_company_and_requirements(db):
    from app.services.chat_agent import ToolBox

    tender = make_tender(db)
    analyze_tender(db, tender)
    company = make_company(db)
    evaluate_tender(db, tender, company)
    box = ToolBox(db, tender, company)

    saved = box.call("update_company_field", {"field": "city", "value": "Mumbai"})
    assert saved == {"saved": "city", "value": "Mumbai"}
    assert company.city == "Mumbai"

    requirement = tender.requirements[0]
    result = box.call("set_requirement_status", {"requirement_id": requirement.id, "status": "waived"})
    assert result["status"] == "waived"

    box.call("save_company_fact", {"key": "iso_9001", "value": "certified", "label": "ISO 9001"})
    assert any(fact.key == "iso_9001" for fact in company.facts)

    rejected = box.call("update_company_field", {"field": "id", "value": "1"})
    assert "error" in rejected
