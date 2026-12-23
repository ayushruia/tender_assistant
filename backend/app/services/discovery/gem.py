"""Best-effort GeM discovery over plain HTTP.

GeM protects the bid listing with a JavaScript challenge, so this adapter often
receives a challenge page instead of results. It is kept as a fast path for
networks where the listing is served directly; browser discovery
(``browser_gem.py``) is the reliable option.
"""
from __future__ import annotations

import json
import re

import httpx
from bs4 import BeautifulSoup

from ...config import settings


class DiscoveryError(RuntimeError):
    pass


class DiscoveredTender:
    def __init__(
        self,
        external_id: str = "",
        title: str = "",
        buyer: str = "",
        department: str = "",
        state: str = "",
        category: str = "",
        closing_raw: str = "",
        url: str = "",
        documents: list[str] | None = None,
        note: str = "",
    ) -> None:
        self.external_id = external_id
        self.title = title
        self.buyer = buyer
        self.department = department
        self.state = state
        self.category = category
        self.closing_raw = closing_raw
        self.url = url
        self.documents = documents or []
        self.note = note

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _headers() -> dict[str, str]:
    return {
        "User-Agent": settings.http_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }


def looks_like_bid_number(query: str) -> bool:
    return bool(re.search(r"GEM/\d{4}/[A-Z]/\d+", query, re.IGNORECASE))


class GemDiscovery:
    source = "gem"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.gem_base_url).rstrip("/")

    def search(self, query: str) -> list[DiscoveredTender]:
        try:
            docs = self._search_docs(query)
        except DiscoveryError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise DiscoveryError(str(exc)) from exc

        results = []
        for doc in docs:
            bid = _first(doc.get("b_bid_number"))
            if not bid:
                continue
            results.append(
                DiscoveredTender(
                    external_id=bid,
                    title=_first(doc.get("bbt_title")) or _first(doc.get("b_category_name")) or bid,
                    buyer=_first(doc.get("ba_official_details_minName")),
                    department=_first(doc.get("ba_official_details_deptName")),
                    category=_first(doc.get("b_category_name")),
                    closing_raw=_first(doc.get("final_end_date_sort")),
                    url=f"{self.base_url}/showbidDocument/{doc.get('id')}",
                    note="Discovered on GeM via HTTP search",
                )
            )
        if not results:
            raise DiscoveryError(
                "GeM returned no parsable results (bot protection). Use browser discovery or upload the bid document."
            )
        return results[:15]

    def _search_docs(self, query: str) -> list[dict]:
        with httpx.Client(headers=_headers(), timeout=settings.http_timeout, follow_redirects=True) as client:
            landing = client.get(f"{self.base_url}/all-bids")
            landing.raise_for_status()
            soup = BeautifulSoup(landing.text, "html.parser")
            token_input = soup.find("input", {"name": "csrf_bd_gem_nk"})
            token = token_input.get("value", "") if token_input else ""
            if not token:
                raise DiscoveryError(
                    "GeM served a bot-challenge page instead of the bid listing. Use the browser scraper."
                )
            payload = {
                "param": {"searchBid": query, "searchType": "fullText"},
                "filter": {
                    "bidStatusType": "ongoing_bids",
                    "byType": "all",
                    "highBidValue": "",
                    "byEndDate": {"from": "", "to": ""},
                    "sort": "Bid-End-Date-Oldest",
                },
            }
            response = client.post(
                f"{self.base_url}/all-bids-data",
                data={"payload": json.dumps(payload), "csrf_bd_gem_nk": token},
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": f"{self.base_url}/all-bids",
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                },
            )
            if response.status_code == 403:
                raise DiscoveryError("GeM blocked the search request (HTTP 403). Use the browser scraper.")
            response.raise_for_status()
            payload_json = response.json()
            return payload_json.get("response", {}).get("response", {}).get("docs", [])


def _first(value):
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def discover(query: str, mode: str = "auto", base_url: str | None = None) -> list[DiscoveredTender]:
    """Run discovery with the requested strategy.

    mode: auto | browser | http | manual
    """
    from .browser_gem import BrowserGemDiscovery

    browser = BrowserGemDiscovery()
    http = GemDiscovery(base_url)
    if mode in {"browser", "auto"} and browser.available:
        try:
            return browser.search(query)
        except DiscoveryError:
            if mode == "browser":
                raise
    if mode in {"http", "auto"}:
        return http.search(query)
    if mode == "manual":
        return [DiscoveredTender(external_id=query, title=query, note="Manual entry")]
    if mode == "browser":
        raise DiscoveryError("Browser discovery is unavailable: install Playwright first.")
    return [DiscoveredTender(external_id=query, title=query, note="Manual entry")]
