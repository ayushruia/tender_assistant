"""GeM discovery through a real browser on the user's machine.

GeM protects bidplus.gem.gov.in with a JavaScript bot challenge (Radware), so a
plain HTTP client gets a challenge page instead of the bid listing. This adapter
drives Chromium/Chrome through Playwright with a persistent browser profile,
types the query into the bid search box and captures the JSON response of the
site's own ``/all-bids-data`` call.

Install (on the laptop that runs the portal)::

    pip install playwright
    playwright install chromium        # or use an installed Chrome below

Environment:
    GEM_BROWSER_CHANNEL=chrome          # use installed Google Chrome
    GEM_BROWSER_HEADLESS=0             # show the window (helps with CAPTCHAs)
    GEM_BROWSER_CDP_URL=http://127.0.0.1:9222  # attach to a running Chrome
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs

from ...config import settings
from .gem import DiscoveredTender, DiscoveryError

STEALTH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-dev-shm-usage",
]
STEALTH_SCRIPT = "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
CAPTCHA_MARKERS = ("what code is in the image", "support id is", "please enable javascript to view")


def _first(value):
    if isinstance(value, list):
        return value[0] if value else ""
    return value or ""


def _trigger_search(page) -> None:
    """Click GeM's actual search button (Enter is not reliably bound)."""
    button = page.locator("#searchBidRA")
    if button.count():
        button.first.click()
    else:
        page.press("#searchBid", "Enter")


def _run_search(page, query: str, timeout_ms: int = 30000) -> list[dict]:
    """Type the query, click search and return the docs of the matching response.

    GeM fires several POSTs to /all-bids-data (initial listing, filters, search),
    so responses are matched by the search term inside the request payload.
    """
    captured: list[tuple[str, dict]] = []

    def handler(response) -> None:
        if "/all-bids-data" not in response.url or response.request.method != "POST":
            return
        body = response.request.post_data or ""
        try:
            payload = json.loads(parse_qs(body).get("payload", ["{}"])[0])
        except (json.JSONDecodeError, IndexError):
            payload = {}
        search_text = str(payload.get("param", {}).get("searchBid", ""))
        try:
            data = response.json()
        except Exception:  # noqa: BLE001 - non-JSON error page
            return
        captured.append((search_text, data))

    page.on("response", handler)
    try:
        page.fill("#searchBid", "")
        page.fill("#searchBid", query)
        _trigger_search(page)
        waited = 0
        while waited < timeout_ms:
            page.wait_for_timeout(500)
            waited += 500
            matches = [data for text, data in captured if text.strip().lower() == query.strip().lower()]
            if matches:
                docs = matches[-1].get("response", {}).get("response", {}).get("docs", [])
                if docs:
                    return docs
    finally:
        page.remove_listener("response", handler)
    return []


class BrowserGemDiscovery:
    source = "gem"

    def __init__(self) -> None:
        self.base_url = settings.gem_base_url.rstrip("/")

    @property
    def available(self) -> bool:
        try:
            import playwright  # noqa: F401

            return True
        except ImportError:
            return False

    # -- browser plumbing ---------------------------------------------------
    @property
    def profile_dir(self) -> Path:
        path = (
            Path(settings.gem_browser_profile_dir).expanduser()
            if settings.gem_browser_profile_dir
            else settings.data_dir / "browser_profile"
        )
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _open_context(self, playwright):
        """Return (context, owned). owned=False means it is the user's browser."""
        if settings.gem_browser_cdp_url:
            browser = playwright.chromium.connect_over_cdp(settings.gem_browser_cdp_url)
            if browser.contexts:
                return browser.contexts[0], False
            return browser.new_context(), True

        launch_kwargs: dict = {
            "headless": settings.gem_browser_headless,
            "locale": "en-IN",
            "user_agent": settings.http_user_agent,
            "viewport": {"width": 1366, "height": 900},
            "args": STEALTH_ARGS,
        }
        if settings.gem_browser_channel:
            launch_kwargs["channel"] = settings.gem_browser_channel
        elif settings.gem_browser_executable:
            launch_kwargs["executable_path"] = settings.gem_browser_executable
        context = playwright.chromium.launch_persistent_context(str(self.profile_dir), **launch_kwargs)
        return context, True

    def _open_page(self, playwright):
        context, owned = self._open_context(playwright)
        page = context.new_page()
        page.add_init_script(STEALTH_SCRIPT)
        return context, page, owned

    @staticmethod
    def _close(context, page, owned: bool) -> None:
        if owned:
            context.close()
        else:
            page.close()

    # -- public API ---------------------------------------------------------
    def search(self, query: str) -> list[DiscoveredTender]:
        if not self.available:
            raise DiscoveryError(
                "Playwright is not installed. Run: pip install playwright && playwright install chromium"
            )
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as playwright:
                context, page, owned = self._open_page(playwright)
                try:
                    page.goto(f"{self.base_url}/all-bids", wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_selector("#searchBid", timeout=45000)
                    try:
                        page.wait_for_selector("a.bid_no_hover", timeout=30000)
                    except PlaywrightTimeout:
                        pass  # the search can still work without the initial listing

                    docs = _run_search(page, query)
                    results = [self._to_tender(doc) for doc in docs if doc.get("b_bid_number")]
                    if not results and re.search(r"GEM/\d{4}/[A-Z]/\d+", query, re.IGNORECASE):
                        results = [DiscoveredTender(external_id=query.upper(), title=query)]
                    if not results:
                        raise DiscoveryError(f"No GeM bids matched '{query}'.")
                    return results[:15]
                finally:
                    self._close(context, page, owned)
        except PlaywrightTimeout as exc:
            raise DiscoveryError(f"Timed out waiting for GeM: {exc}") from exc
        except DiscoveryError:
            raise
        except Exception as exc:  # noqa: BLE001 - surface browser errors to the UI
            raise DiscoveryError(f"Browser discovery failed: {exc}") from exc

    def fetch_documents(self, query_or_url: str) -> list[tuple[str, bytes]]:
        """Download the bid document(s) for a GeM bid using the browser session."""
        if not self.available:
            raise DiscoveryError("Playwright is not installed.")
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        from playwright.sync_api import sync_playwright

        saved: list[tuple[str, bytes]] = []
        with sync_playwright() as playwright:
            context, page, owned = self._open_page(playwright)
            try:
                page.goto(f"{self.base_url}/all-bids", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_selector("#searchBid", timeout=45000)
                try:
                    page.wait_for_selector("a.bid_no_hover", timeout=30000)
                except PlaywrightTimeout:
                    pass

                url = query_or_url
                if not url.startswith("http"):
                    docs = _run_search(page, query_or_url)
                    if not docs:
                        raise DiscoveryError(f"No GeM bid found for {query_or_url}")
                    url = f"{self.base_url}/showbidDocument/{docs[0]['id']}"

                downloaded = self._download(page, url, PlaywrightTimeout)
                if downloaded and downloaded[1][:4] == b"%PDF":
                    saved.append(downloaded)
                else:
                    html = page.content()
                    if any(marker in html.lower() for marker in CAPTCHA_MARKERS):
                        raise DiscoveryError(
                            "GeM presented a CAPTCHA. Run the portal with GEM_BROWSER_HEADLESS=0 once, "
                            "solve it in the browser window, and retry - the profile keeps the cookie."
                        )
                    links = set(re.findall(r'href="([^"]+\.pdf[^"]*)"', html, re.IGNORECASE))
                    links |= set(re.findall(r'href="(/showbidDocument/\d+)"', html))
                    for link in list(links)[:8]:
                        target = link if link.startswith("http") else self.base_url + link
                        item = self._download(page, target, PlaywrightTimeout)
                        if item and item[1][:4] == b"%PDF":
                            saved.append(item)
                    if not saved:
                        raise DiscoveryError(
                            f"GeM did not return a bid document for {url}. Open the bid page in a browser to check it."
                        )
            finally:
                self._close(context, page, owned)
        return saved

    @staticmethod
    def _download(page, url: str, timeout_error) -> tuple[str, bytes] | None:
        """Navigate to url and capture the resulting download (PDF)."""
        try:
            with page.expect_download(timeout=60000) as info:
                try:
                    page.goto(url, wait_until="commit", timeout=60000)
                except Exception:  # noqa: BLE001 - navigation is replaced by a download
                    pass
            download = info.value
            path = download.path()
            data = Path(path).read_bytes() if path else b""
            return download.suggested_filename or "gem_bid.pdf", data
        except timeout_error:
            return None

    # -- parsing ------------------------------------------------------------
    def _to_tender(self, doc: dict) -> DiscoveredTender:
        bid_number = _first(doc.get("b_bid_number"))
        title = _first(doc.get("bbt_title")) or _first(doc.get("b_category_name")) or bid_number
        return DiscoveredTender(
            external_id=bid_number,
            title=title,
            buyer=_first(doc.get("ba_official_details_minName")),
            department=_first(doc.get("ba_official_details_deptName")),
            category=_first(doc.get("b_category_name")),
            closing_raw=_first(doc.get("final_end_date_sort")),
            url=f"{self.base_url}/showbidDocument/{doc.get('id')}",
            note="Discovered on GeM via browser search",
        )
