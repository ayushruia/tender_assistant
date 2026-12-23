"""Fetch a tender source from a URL: PDF, HTML page with PDF links, or text."""
from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from ..config import settings


@dataclass
class FetchedSource:
    files: list[tuple[str, bytes]] = field(default_factory=list)
    text: str = ""
    warning: str = ""


def _headers() -> dict[str, str]:
    return {
        "User-Agent": settings.http_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/pdf,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
    }


def _filename(url: str, response: httpx.Response, default: str = "document.pdf") -> str:
    disposition = response.headers.get("content-disposition", "")
    if 'filename="' in disposition:
        name = disposition.split('filename="', 1)[1].split('"', 1)[0]
        if name:
            return name
    tail = urlparse(url).path.rstrip("/").split("/")[-1]
    if tail and "." in tail:
        return tail
    return default


def _is_pdf(response: httpx.Response) -> bool:
    return response.content[:4] == b"%PDF" or "pdf" in response.headers.get("content-type", "")


def fetch_url(url: str, max_documents: int = 5, max_bytes: int = 30 * 1024 * 1024) -> FetchedSource:
    """Best-effort fetch of a tender page. Never raises for GeM browser issues."""
    warning = ""
    if "bidplus.gem.gov.in" in url:
        try:
            from .discovery.browser_gem import BrowserGemDiscovery

            discovery = BrowserGemDiscovery()
            if discovery.available:
                return FetchedSource(files=discovery.fetch_documents(url))
        except Exception as exc:  # noqa: BLE001 - fall back to plain HTTP
            warning = str(exc)

    try:
        with httpx.Client(headers=_headers(), timeout=45, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            if _is_pdf(response):
                return FetchedSource(files=[(_filename(url, response), response.content)], warning=warning)

            content_type = response.headers.get("content-type", "")
            if "html" in content_type or "xml" in content_type:
                soup = BeautifulSoup(response.text, "html.parser")
                links: list[str] = []
                for anchor in soup.find_all("a", href=True):
                    href = anchor["href"]
                    lowered = href.lower()
                    if ".pdf" in lowered or "download" in lowered and "document" in lowered:
                        absolute = urljoin(url, href)
                        if absolute not in links:
                            links.append(absolute)
                files: list[tuple[str, bytes]] = []
                for link in links[:max_documents]:
                    try:
                        document = client.get(link)
                        if not document.ok or len(document.content) > max_bytes:
                            continue
                        if _is_pdf(document):
                            files.append((_filename(link, document), document.content))
                    except httpx.HTTPError:
                        continue
                if files:
                    return FetchedSource(files=files, warning=warning)
                text = soup.get_text("\n")
                return FetchedSource(text=text, warning=warning)

            return FetchedSource(text=response.text, warning=warning)
    except httpx.HTTPError as exc:
        return FetchedSource(
            warning=(warning + " " if warning else "") + f"Could not fetch {url}: {exc}"
        )
