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


def test_ai_provider_settings():
    from app.services.llm import llm

    with TestClient(app) as client:
        providers = client.get("/api/ai/providers")
        assert providers.status_code == 200
        catalog = providers.json()
        assert len(catalog) >= 5
        assert any(item["id"] == "ollama" and item["local"] for item in catalog)
        assert any(item["id"] == "openrouter" for item in catalog)
        assert any(item["id"] == "deepseek" and not item["keyless"] for item in catalog)

        keyless = {item["id"]: item for item in catalog if item["keyless"]}
        assert {"ovh", "kilo", "grexlabs", "blockrun", "pollinations", "opencode", "aihorde", "ollama"} <= set(keyless)
        assert all(item["configured"] for item in keyless.values())
        assert any("DeepSeek" in model for model in keyless["ovh"]["models"])

        try:
            response = client.put(
                "/api/ai/settings",
                json={"provider": "groq", "model": "llama-3.3-70b-versatile", "api_key": "test-key"},
            )
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["provider"] == "groq"
            assert body["has_key"] is True
            assert body["keyless"] is False
            assert body["mode"] == "llm"

            current = client.get("/api/ai/settings").json()
            assert current["model"] == "llama-3.3-70b-versatile"
            assert current["provider"] == "groq"

            # Keyless providers run in LLM mode with no API key and drop the previous key.
            keyless_response = client.put("/api/ai/settings", json={"provider": "ovh"})
            assert keyless_response.status_code == 200, keyless_response.text
            keyless_body = keyless_response.json()
            assert keyless_body["provider"] == "ovh"
            assert keyless_body["model"] == "DeepSeek-V4.1-Flash-1017"
            assert keyless_body["has_key"] is False
            assert keyless_body["keyless"] is True
            assert keyless_body["mode"] == "llm"
            assert llm.available is True
            assert llm.api_key == ""

            # Official DeepSeek with a key.
            deepseek_response = client.put(
                "/api/ai/settings",
                json={"provider": "deepseek", "model": "deepseek-chat", "api_key": "ds-test"},
            )
            assert deepseek_response.status_code == 200, deepseek_response.text
            deepseek_body = deepseek_response.json()
            assert deepseek_body["provider"] == "deepseek"
            assert deepseek_body["has_key"] is True
            assert deepseek_body["mode"] == "llm"
        finally:
            client.put("/api/ai/settings", json={"provider": "guided"})
            llm.apply("guided")
