"""Seed a realistic demo workspace so the portal is usable offline."""
from __future__ import annotations

import os
from datetime import datetime, timedelta

from .models import Company, CompanyDocument, CompanyFact, Tender, TenderDocument
from .services import generator
from .services.checklist import evaluate_tender
from .services.extract import analyze_tender
from .services.storage import save_bytes

DEMO_BID_TEXT = """Government of India
Government e Marketplace (GeM)
BID DOCUMENT / REQUEST FOR BID

Bid No.: GEM/2026/B/8123456
Bid End Date / Bid Submission End Date: 22-01-2027 15:00:00
Bid Opening Date: 22-01-2027 15:30:00
Total Quantity: 40

Buyer: Ministry of Electronics and Information Technology
Department: National Informatics Centre
Category: Laptop - Notebook (V3)

Estimated Bid Value: Rs. 48,00,000
EMD Amount: Rs. 96,000
Tender Fee: Rs. 1,500
ePBG Percentage: 5%

ELIGIBILITY CRITERIA
1. The bidder must have a valid GST registration certificate and PAN card.
2. Minimum average annual turnover of Rs. 9,60,000 in the last three financial years.
3. The bidder must have experience of similar works / supply of laptops to a government buyer.
4. Valid Udyam / MSME registration certificate is required for MSE bidders.
5. Bidders must submit an ISO 9001 certificate.
6. OEM authorization letter / manufacturer authorization form is mandatory for resellers.
7. The product must have BIS / ISI certification as per Indian Standards.
8. Bid Security Declaration is accepted in lieu of EMD for MSEs.
9. An affidavit of non-blacklisting, duly notarized, must be uploaded.
10. Integrity Pact, if applicable, must be signed by the bidder.

DOCUMENTS TO BE UPLOADED
- Copy of GST certificate
- Copy of PAN card
- Audited financial statements / CA turnover certificate
- Work orders and completion certificates for similar supply
- Udyam certificate
- ISO 9001:2015 certificate
- OEM authorisation letter
- BIS licence for the offered model
- Non-blacklisting affidavit
- Technical compliance sheet
- Price bid / BOQ

Annexure A: Technical Compliance Sheet
Annexure B: Financial Bid / BOQ Format
Annexure C: Bid Security Declaration
Annexure D: Manufacturer Authorisation Form
Annexure E: Integrity Pact

Pre-bid meeting: 10-01-2027 11:00:00 at NIC HQ, New Delhi.
Bids must be submitted online on GeM before the bid end date. Bidders are advised to
upload all documents well before the closing time. GeM will not accept late bids.

For any clarification, contact the buyer through the GeM bid clarification window.
"""

DEMO_COMPANY = {
    "name": "Sundara Infratech",
    "legal_name": "Sundara Infratech Private Limited",
    "gstin": "07AABCS1429B1Z8",
    "pan": "AABCS1429B",
    "cin": "U72900DL2018PTC334567",
    "udyam": "UDYAM-DL-03-0012345",
    "msme_category": "Micro",
    "address": "B-42, Okhla Industrial Estate, Phase III",
    "city": "New Delhi",
    "state": "Delhi",
    "pincode": "110020",
    "email": "bids@sundarainfratech.example",
    "phone": "+91 98100 22334",
    "website": "https://sundarainfratech.example",
    "employees": 42,
    "annual_turnover": {"2023-24": 18500000, "2024-25": 22400000, "2025-26": 26100000},
    "bank_details": {
        "bank": "State Bank of India",
        "account_name": "Sundara Infratech Private Limited",
        "account_number": "3021XXXXXXXX4512",
        "ifsc": "SBIN0001234",
    },
    "authorised_signatory": "Ramesh Kumar",
    "signatory_designation": "Managing Director",
}


def seed_if_empty(db) -> bool:
    if os.environ.get("TENDER_SEED_DEMO", "1") in {"0", "false", "False"}:
        return False
    if db.query(Company).first() is not None:
        return False

    company = Company(**DEMO_COMPANY)
    db.add(company)
    db.commit()
    db.refresh(company)

    # Documents the company already has (metadata only; uploads can replace them).
    for kind, filename in [
        ("gst_certificate", "GST_certificate.pdf"),
        ("pan_card", "PAN_card.pdf"),
        ("udyam_certificate", "Udyam_certificate.pdf"),
        ("bank_details", "cancelled_cheque.pdf"),
    ]:
        db.add(
            CompanyDocument(
                company_id=company.id,
                kind=kind,
                filename=filename,
                stored_path="",
                mime="application/pdf",
                status="on_file",
                notes="Seeded demo document - replace with a real upload.",
            )
        )
    db.add(
        CompanyFact(
            company_id=company.id,
            key="iso_9001",
            label="ISO 9001:2015",
            value="Certified (certificate no. IN-2025-8891)",
            category="certification",
        )
    )
    db.commit()

    closing = datetime.now() + timedelta(days=21)
    tender = Tender(
        source="gem",
        external_id="GEM/2026/B/8123456",
        title="Supply of Laptop - Notebook (V3) to NIC",
        buyer="Ministry of Electronics and Information Technology",
        department="National Informatics Centre",
        category="Laptop - Notebook (V3)",
        closing_at=closing.replace(hour=15, minute=0, second=0, microsecond=0),
        opening_at=closing.replace(hour=15, minute=30, second=0, microsecond=0),
        estimated_value=4800000,
        emd=96000,
        tender_fee=1500,
        url="https://bidplus.gem.gov.in/showbidDocument/demo",
        status="discovered",
        raw={"seeded": True, "note": "Demo GeM bid for local exploration"},
    )
    db.add(tender)
    db.commit()
    db.refresh(tender)

    saved = save_bytes(DEMO_BID_TEXT.encode(), "GEM_2026_B_8123456_bid_document.txt", "seed")
    db.add(
        TenderDocument(
            tender_id=tender.id,
            kind="bid_document",
            filename="GEM_2026_B_8123456_bid_document.txt",
            stored_path=str(saved.path),
            mime="text/plain",
            size=saved.size,
            sha256=saved.sha256,
            text=DEMO_BID_TEXT,
            pages=1,
        )
    )
    db.commit()
    db.refresh(tender)

    analyze_tender(db, tender)
    db.refresh(tender)
    evaluate_tender(db, tender, company)
    db.refresh(tender)
    try:
        generator.generate_documents(db, tender, company)
    except Exception:  # never block app startup on demo generation
        db.rollback()

    # A few past/peer tenders so the V2 insights preview has something to compare.
    for title, value, days in [
        ("Supply of Laptop - Notebook (V3) to NIC", 4600000, -60),
        ("Procurement of Desktop Computers for State Data Centre", 5200000, -120),
        ("Supply of Computer Printers to EPFO", 1800000, -30),
    ]:
        db.add(
            Tender(
                source="gem",
                external_id=f"GEM/2025/B/{abs(days)}001",
                title=title,
                buyer="Various government buyers",
                category="Computer hardware",
                estimated_value=value,
                closing_at=datetime.now() + timedelta(days=days),
                status="closed",
                raw={"seeded": True, "historical": True},
            )
        )
    db.commit()
    return True
