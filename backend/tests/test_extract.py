"""Heuristic tender analysis tests."""
from app.models import Tender, TenderDocument
from app.services.extract import analyze_tender

BID_TEXT = """GeM Bid Document
Bid No.: GEM/2026/B/1234567
Bid Submission End Date: 15-02-2027 15:00:00
EMD Amount: Rs. 50,000
Tender Fee: Rs. 1,000

Eligibility:
- Copy of GST registration certificate
- Copy of PAN card
- Minimum average annual turnover of Rs. 20,00,000
- The bidder must have experience of similar works in the last three years.
- Udyam / MSME registration certificate
- ISO 9001 certificate
- OEM authorisation letter for resellers
- BIS licence as per Indian Standards
- Non-blacklisting affidavit, notarized

Annexure A: Technical Compliance Sheet
Annexure B: Price Bid / BOQ
"""


def make_tender(db):
    tender = Tender(
        source="gem",
        external_id="GEM/2026/B/1234567",
        title="Test tender",
        buyer="Test buyer",
        status="discovered",
    )
    db.add(tender)
    db.commit()
    db.refresh(tender)
    db.add(
        TenderDocument(
            tender_id=tender.id,
            filename="bid.txt",
            mime="text/plain",
            text=BID_TEXT,
        )
    )
    db.commit()
    db.refresh(tender)
    return tender


def test_heuristic_extraction_finds_requirements(db):
    tender = make_tender(db)
    analyze_tender(db, tender)

    codes = {r.code for r in tender.requirements}
    expected = {
        "gst_registration",
        "pan_card",
        "udyam_registration",
        "turnover",
        "experience",
        "iso_certificate",
        "oem_authorization",
        "bis_certificate",
        "emd",
        "non_blacklisting",
        "affidavit",
        "price_bid",
        "technical_bid",
    }
    assert expected.issubset(codes)
    assert any(code.startswith("annexure_") for code in codes)


def test_amounts_and_closing_date_are_parsed(db):
    tender = make_tender(db)
    analyze_tender(db, tender)
    assert tender.emd == 50000
    assert tender.tender_fee == 1000
    assert tender.closing_at is not None
    assert tender.closing_at.day == 15
    assert tender.closing_at.month == 2
    assert tender.status == "analyzed"
    assert "requirements extracted" in tender.summary


def test_reanalysis_replaces_requirements_without_duplicates(db):
    tender = make_tender(db)
    analyze_tender(db, tender)
    first = len(tender.requirements)
    analyze_tender(db, tender)
    db.refresh(tender)
    assert len(tender.requirements) == first
