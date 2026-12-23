"""V2 preview: competition, pricing and win-probability heuristics.

Real competitor data needs bid-result scraping; until that is wired up these
numbers are clearly-labelled heuristics computed from the workspace.
"""
from __future__ import annotations

import re

from ..models import Tender
from ..schemas import InsightPoint, InsightsOut
from .checklist import requirement_counts
from .company import completeness


def _similar(db, tender: Tender) -> list[Tender]:
    peers = db.query(Tender).filter(Tender.id != tender.id).all()
    tokens = set(_tokens(f"{tender.title} {tender.category}"))
    scored = []
    for peer in peers:
        peer_tokens = set(_tokens(f"{peer.title} {peer.category}"))
        overlap = len(tokens & peer_tokens)
        if overlap:
            scored.append((overlap, peer))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [peer for _, peer in scored[:5]]


def _tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z]{4,}", text.lower()) if token not in {"tender", "supply", "goods"}]


def insights_for(db, tender: Tender, company) -> InsightsOut:
    similar = _similar(db, tender)
    counts = requirement_counts(tender)
    missing = counts.get("missing", 0) + counts.get("pending", 0)
    profile = completeness(company).score

    estimated = tender.estimated_value
    low = round(estimated * 0.88) if estimated else None
    high = round(estimated * 0.96) if estimated else None

    # More similar tenders in the workspace -> busier category -> lower win chance.
    pressure = min(len(similar) * 4, 20)
    win = max(10, min(90, 55 + int(profile * 0.25) - missing * 3 - pressure))

    if len(similar) <= 1:
        competition = "Low (estimate)"
    elif len(similar) <= 4:
        competition = "Moderate (estimate)"
    else:
        competition = "High (estimate)"

    points = [
        InsightPoint(
            label="Document readiness",
            value=f"{len(tender.requirements) - missing}/{len(tender.requirements)} ready",
            detail="Satisfied requirements raise your technical qualification chance.",
        ),
        InsightPoint(
            label="Company profile",
            value=f"{profile}% complete",
            detail="A complete profile prevents rejection on eligibility documents.",
        ),
        InsightPoint(
            label="EMD exposure",
            value=f"₹{tender.emd:,.0f}" if tender.emd is not None else "Not detected",
            detail="MSE / startup exemption applies only where the bid permits it.",
        ),
        InsightPoint(
            label="Suggested price band",
            value=f"₹{low:,.0f} - ₹{high:,.0f}" if low and high else "Needs estimated value",
            detail="88-96% of the estimated value; validate against the BOQ and your margins.",
        ),
    ]
    if tender.closing_at:
        points.append(
            InsightPoint(
                label="Bid closing",
                value=tender.closing_at.strftime("%d %b %Y, %H:%M"),
                detail="Upload early; GeM submissions are not accepted after the deadline.",
            )
        )

    return InsightsOut(
        tender_id=tender.id,
        competition=competition,
        estimated_value=estimated,
        recommended_price_low=low,
        recommended_price_high=high,
        win_probability=win,
        points=points,
        similar_tenders=[
            {
                "id": peer.id,
                "title": peer.title,
                "buyer": peer.buyer,
                "estimated_value": peer.estimated_value,
                "closing_at": peer.closing_at.isoformat() if peer.closing_at else None,
            }
            for peer in similar
        ],
        note=(
            "V2 preview: these are heuristics from the data in this workspace. Competitor bids, "
            "historical award prices and win rates will come from scraping GeM bid results."
        ),
    )
