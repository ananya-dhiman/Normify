"""
fssai_scraper.py — Scraper for FSSAI "What's New" notifications (fssai.gov.in)

The old /cms/*.php static-HTML pages this scraper originally targeted no
longer exist — fssai.gov.in was rebuilt as a React SPA and those routes now
404 inside the app shell. All notification categories (Advisories/Orders,
Gazette, Notifications, Press Note, Tenders, Vacancy, etc.) now live on a
single client-rendered listing page:

    https://www.fssai.gov.in/whats-new

Extraction strategy:
  - Render the page with headless Chrome (server returns an empty <div
    id="root"> shell — no static HTML to parse without JS execution).
  - Each item is the deepest <div> containing "[Updated on : DD-MM-YYYY]"
    with no matching child (confirmed by DOM inspection — there is no
    stable class name to select on, this SPA build has none).
  - Extract title (text minus the date tag and leading "N." index),
    date, and the item's PDF link if present.
  - Download and extract PDF text via BaseScraper.fetch_pdf_text()
    (confirmed working with plain requests — no session/CSRF needed).

Scope: walks all ~5 pages of the unfiltered listing (numbered buttons
with no stable class name — matched by their visible text, "1".."5" —
and no URL parameters, so paging is done via Selenium clicks rather
than a fetchable query string).
"""

import re
import time
from datetime import datetime
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

from scrapers.base_scraper import BaseScraper, RawUpdate

WHATS_NEW_URL = "https://www.fssai.gov.in/whats-new"

DATE_RE = re.compile(r"\[Updated\s+on\s*:\s*(\d{2}-\d{2}-\d{4})\]", re.IGNORECASE)


class FSSAIScraper(BaseScraper):
    SOURCE_NAME = "FSSAI"
    BASE_URL = "https://www.fssai.gov.in"
    MAX_PAGES = 5  # matches the portal's own pagination — see module docstring

    def scrape(self) -> list[RawUpdate]:
        print("[FSSAI] Logic: Selenium Headless Rendering of /whats-new")
        results: list[RawUpdate] = []
        seen_urls: set[str] = set()  # shared across pages so a repeat PDF isn't re-downloaded
        driver = None

        try:
            opts = Options()
            opts.add_argument("--headless=new")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--window-size=1920,1080")
            opts.add_argument(f"user-agent={self.HEADERS['User-Agent']}")

            service = Service(self.resolve_chromedriver_path())
            driver = webdriver.Chrome(service=service, options=opts)
            driver.set_page_load_timeout(30)

            print(f"[FSSAI] Navigating to {WHATS_NEW_URL}")
            driver.get(WHATS_NEW_URL)

            print("[FSSAI] Waiting for content to render...")
            time.sleep(10)

            for page_num in range(1, self.MAX_PAGES + 1):
                soup = BeautifulSoup(driver.page_source, "html.parser")
                items = self._parse_items(soup, seen_urls)
                print(f"[FSSAI] Page {page_num}: found {len(items)} items.")

                for item in items:
                    results.append(self._enrich_with_pdf(item))
                    time.sleep(0.5)  # polite delay between PDF downloads

                if page_num == self.MAX_PAGES:
                    break

                next_page = page_num + 1
                buttons = driver.find_elements(
                    "xpath", f"//button[normalize-space(text())='{next_page}']"
                )
                if not buttons:
                    print(f"[FSSAI] No button for page {next_page} — stopping early.")
                    break

                driver.execute_script("arguments[0].click();", buttons[0])
                time.sleep(6)  # AJAX-rendered page swap, not a full navigation

        except Exception as e:
            print(f"[FSSAI] Scraper failed: {e}")
        finally:
            if driver:
                driver.quit()

        print(f"[FSSAI] Successfully extracted {len(results)} items.")
        return results

    def _parse_items(self, soup: BeautifulSoup, seen_urls: set[str]) -> list[RawUpdate]:
        """
        Find the deepest elements containing an [Updated on : DD-MM-YYYY]
        tag (no descendant also matches it) — this is the per-item card.
        There are no stable class names in this SPA build to select on.

        seen_urls is shared across all pages of one scrape() call so the
        same PDF isn't re-downloaded if a listing repeats an item across
        pages (observed in practice on this SPA).
        """
        candidates = soup.find_all(
            lambda tag: tag.name in ("div", "li", "p") and DATE_RE.search(tag.get_text())
        )
        leaf_items = [
            c for c in candidates
            if not any(DATE_RE.search(child.get_text()) for child in c.find_all(["div", "li", "p"]) if child is not c)
        ]

        results = []

        for item in leaf_items:
            text = item.get_text(separator=" ", strip=True)
            date_match = DATE_RE.search(text)
            date_str = date_match.group(1) if date_match else ""

            title = DATE_RE.sub("", text).strip()
            title = re.sub(r"^\d+\.\s*", "", title)  # strip leading "N." index
            title = re.sub(r"\s+", " ", title)

            if not title or len(title) < 6:
                continue

            pdf_link = item.find("a", href=re.compile(r"\.pdf", re.IGNORECASE))
            pdf_url = self._abs_url(pdf_link["href"]) if pdf_link and pdf_link.get("href") else None

            if pdf_url:
                if pdf_url in seen_urls:
                    continue
                seen_urls.add(pdf_url)

            results.append(
                RawUpdate(
                    title=title[:300],
                    url=pdf_url or WHATS_NEW_URL,
                    source=self.SOURCE_NAME,
                    raw_text=title,  # replaced by PDF text in _enrich_with_pdf
                    scraped_at=datetime.utcnow(),
                    date_str=date_str,
                )
            )

        return results

    def _enrich_with_pdf(self, update: RawUpdate) -> RawUpdate:
        """
        If the item's URL points to a PDF, run it through the extraction
        cascade and record both the text and how well it came out.

        On failure raw_text stays as the title, but extraction_quality
        marks it 'failed' so downstream consumers can tell a real document
        from a title-only stub.
        """
        if update.url and re.search(r"\.pdf(\?|$)", update.url, re.IGNORECASE):
            result = self.fetch_pdf(update.url)
            update.extraction_method = result.method
            update.extraction_quality = result.quality
            update.extraction_words = result.word_count
            if result.text:
                update.raw_text = result.text
        return update

    def _abs_url(self, href: str) -> str:
        """Resolve a relative href to an absolute FSSAI URL."""
        if href.startswith("http://") or href.startswith("https://"):
            return href
        if href.startswith("/"):
            return self.BASE_URL + href
        return self.BASE_URL + "/" + href
