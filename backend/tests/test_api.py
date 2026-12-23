"""API smoke tests."""
from fastapi.testclient import TestClient

from app.main import app


def test_health_and_company_endpoints():
    with TestClient(app) as client:
        assert client.get("/api/health").json()["ok"] is True
        response = client.get("/api/company")
        assert response.status_code == 200
        assert "completeness" not in response.json()
        completeness = client.get("/api/company/completeness")
        assert completeness.status_code == 200
        assert 0 <= completeness.json()["score"] <= 100


def test_tender_crud_and_manual_discovery():
    with TestClient(app) as client:
        created = client.post(
            "/api/tenders/discover",
            json={"query": "GEM/2026/B/9990001", "source": "manual", "mode": "manual"},
        )
        assert created.status_code == 200
        tender = created.json()["tenders"][0]
        assert tender["external_id"] == "GEM/2026/B/9990001"

        detail = client.get(f"/api/tenders/{tender['id']}")
        assert detail.status_code == 200
        assert detail.json()["requirements"] == []

        listing = client.get("/api/tenders")
        assert listing.status_code == 200
        assert any(item["id"] == tender["id"] for item in listing.json())

        patched = client.patch(f"/api/tenders/{tender['id']}", json={"title": "Renamed tender"})
        assert patched.status_code == 200
        assert patched.json()["title"] == "Renamed tender"


def test_import_from_document_prepares_pack():
    from .test_extract import BID_TEXT

    with TestClient(app) as client:
        response = client.post(
            "/api/tenders/import",
            data={"title": "Imported bid", "auto_prepare": "true"},
            files={"files": ("bid.txt", BID_TEXT, "text/plain")},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        tender = body["tender"]
        assert tender["external_id"] == "GEM/2026/B/1234567"
        assert len(tender["documents"]) == 1
        assert len(tender["requirements"]) > 0
        assert body["prepared"] is True
        assert len(tender["generated_documents"]) > 0
        assert tender["emd"] == 50000


def test_import_from_url_uses_fetched_text(monkeypatch):
    from app.api import tenders as tenders_module
    from app.services.import_source import FetchedSource

    def fake_fetch(url: str) -> FetchedSource:
        assert url == "https://example.com/tender/42"
        return FetchedSource(
            text="Tender notice. GST registration certificate required. EMD Amount: Rs. 5,000. "
            "Bid Submission End Date: 10-03-2027 15:00:00",
            warning="demo warning",
        )

    monkeypatch.setattr(tenders_module, "fetch_url", fake_fetch)
    with TestClient(app) as client:
        response = client.post(
            "/api/tenders/import",
            data={"url": "https://example.com/tender/42", "title": "URL tender", "auto_prepare": "false"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        tender = body["tender"]
        assert tender["title"] == "URL tender"
        assert tender["url"] == "https://example.com/tender/42"
        assert body["warning"] == "demo warning"
        assert len(tender["documents"]) == 1
        assert len(tender["requirements"]) > 0


def test_import_requires_a_source():
    with TestClient(app) as client:
        response = client.post("/api/tenders/import", data={})
        assert response.status_code == 400
