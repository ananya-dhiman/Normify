"""
fssai_scraper.py — Scraper for FSSAI notifications (fssai.gov.in)

Why this needs a browser
------------------------
FSSAI rebuilt its site. The old `/cms/*.php` listing URLs now return roughly
3 KB containing a page title and a viewport tag, with no notifications in the
markup at all, while a browser visiting the same URL shows a full list. The
documents exist and are indexed by search engines, but the server does not put
them in the HTML it hands to a plain HTTP client.

That means no amount of selector fixing helps: the content never arrives.
The previous version of this file used requests plus BeautifulSoup and looked
for U+2666 diamond bullets, and after the redesign it reported
"0 items found" on every category with no indication of why.

So this version drives a real headless Chrome, waits for the listing to
render, and hands the resulting DOM to `fssai_parse.parse_listing`, which is
layout-agnostic and unit-tested against four different markup shapes.

Diagnosing it when it breaks again
----------------------------------
Run the module directly to see what the browser actually received:

    python scrapers/fssai_scraper.py                 # probe, print a report
    python scrapers/fssai_scraper.py --dump          # also save the HTML

The rendered HTML lands in backend/diagnostics/, which is the thing to look
at first. A scraper that cannot say why it found nothing is the real defect.

Requirements
------------
selenium>=4.25 and Chrome or Chromium installed. Selenium 4.6+ resolves the
driver itself, so no chromedriver download is needed. If Selenium or a
browser is missing, this raises on import of the driver and the registry in
scrapers/__init__.py records it as unavailable rather than crashing the app.

Legal: FSSAI notifications are public regulatory documents. A polite delay is
kept between page loads.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Running this file directly puts backend/scrapers on sys.path, not backend,
# so the absolute "scrapers.*" imports below would fail. Fix the path before
# those imports rather than after them, which is where this bootstrap has to
# live even though it reads oddly at the top of a module.
if __package__ in (None, ""):  # executed as a script, not imported
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scrapers.base_scraper import BaseScraper, RawUpdate  # noqa: E402
from scrapers.fssai_parse import parse_listing, summarise_parse  # noqa: E402

DIAGNOSTICS_DIR = Path(__file__).parent.parent / "diagnostics"

# How many paginated pages to fetch per category. Each page is roughly 15-25
# entries, and each page load costs a browser render plus a polite delay.
MAX_PAGES = 2

# Seconds to wait for the listing to appear before giving up on a page.
RENDER_TIMEOUT = 25

# Path suffixes and segments that mark a link as a document worth downloading.
DOCUMENT_SUFFIXES = (".pdf", ".doc", ".docx")
DOCUMENT_SEGMENTS = ("/upload/", "/docs/", "/cms/")


def _looks_like_document(url: str) -> bool:
    """
    True if the URL points at a downloadable document.

    The query string has to come off before the suffix is tested. FSSAI
    appends a CSRF token to every document link, so a real URL looks like

        /docs/food-law/Notification%20dt%2018.09.2026.pdf?csrt=3071907672

    and a plain endswith(".pdf") returns False for all of them. That is a
    silent failure of the worst kind: the scraper skipped every document
    before attempting a single download, and reported "extracted text from
    0/30", which reads like a download or parsing problem. Nothing had been
    downloaded at all.
    """
    from scrapers.listing_parse import is_fetchable_document

    # The implementation moved to listing_parse when MCA turned out to name
    # its documents in the query string rather than the path. This stays as
    # the FSSAI-facing name so the scraper and its tests keep reading
    # naturally.
    return is_fetchable_document(url)


class FSSAIScraper(BaseScraper):
    SOURCE_NAME = "FSSAI"
    BASE_URL = "https://fssai.gov.in"

    # The rebuilt site is a React app served at /food-law/notifications.
    # The unfiltered listing already mixes gazette, draft, ordinary and
    # notice-for-comments entries in date order (1,350 of them as of
    # September 2026), so there is no need to walk categories separately:
    # one listing, newest first, is exactly what an incremental crawl wants.
    LISTING_PATH = "/food-law/notifications"

    # Rows per render. The page offers 10, 25, 50 and 100 in a select; asking
    # for 100 turns four page loads into one.
    ENTRIES_PER_PAGE = "100"

    def __init__(self, fetch_pdfs: bool = True, dump: bool = False,
                 max_items: int | None = None) -> None:
        self.fetch_pdfs = fetch_pdfs
        self.dump = dump
        # Applied before PDF text extraction, not after. The listing returns
        # 97 entries in one render, and enriching all of them to then keep 20
        # means 77 pointless downloads from a government server.
        self.max_items = max_items
        self._driver = None

    # ------------------------------------------------------------ browser --

    def _start_browser(self):
        """
        Starts headless Chrome. Raises with an actionable message rather than
        a bare ImportError, because "selenium missing" and "Chrome missing"
        need different fixes and the caller should be told which.
        """
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
        except ImportError as exc:
            raise RuntimeError(
                "FSSAI needs Selenium because the site renders its listings "
                "in the browser. Install it with: pip install selenium"
            ) from exc

        opts = Options()
        opts.add_argument("--headless=new")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--window-size=1400,1200")
        opts.add_argument("--disable-dev-shm-usage")
        # Presenting as a normal browser, since the whole reason we are here
        # is that the site withholds content from non-browser clients.
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        try:
            return webdriver.Chrome(options=opts)
        except Exception as exc:
            raise RuntimeError(
                f"Could not start Chrome for the FSSAI scraper: "
                f"{type(exc).__name__}: {exc}\n"
                f"Install Google Chrome or Chromium. Selenium 4.6+ finds the "
                f"driver itself, so chromedriver does not need downloading."
            ) from exc

    def _render(self, url: str) -> str:
        """Loads a URL and returns the DOM once the listing has appeared."""
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        self._driver.get(url)

        # Wait for a document link, which is what the parser needs. Falling
        # through on timeout is deliberate: an empty page is a real result
        # worth reporting, not an exception to swallow.
        try:
            WebDriverWait(self._driver, RENDER_TIMEOUT).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "a[href*='.pdf'], a[href*='/upload/'], "
                                      "a[href*='view-gazette']")
                )
            )
        except Exception:
            pass

        # A short settle for content that arrives just after the first link.
        time.sleep(1.5)
        return self._driver.page_source

    def _save_dump(self, label: str, page: int, html: str) -> Path:
        DIAGNOSTICS_DIR.mkdir(exist_ok=True)
        slug = label.lower().replace(" ", "-")
        path = DIAGNOSTICS_DIR / f"rendered-fssai-{slug}-p{page}.html"
        path.write_text(html, encoding="utf-8", errors="replace")
        return path

    # ------------------------------------------------------------- scrape --

    def _listing_url(self) -> str:
        return f"{self.BASE_URL}{self.LISTING_PATH}"

    def _set_entries_per_page(self) -> bool:
        """
        Raises the rows-per-page select from 10 to 100.

        Best-effort: returns False when the control is not found, and the
        caller continues with whatever the default is. Worth attempting
        because it is the difference between 10 and 100 notifications from a
        single render.
        """
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import Select

        for select_el in self._driver.find_elements(By.TAG_NAME, "select"):
            try:
                values = [o.get_attribute("value")
                          for o in Select(select_el).options]
                if self.ENTRIES_PER_PAGE in values:
                    Select(select_el).select_by_value(self.ENTRIES_PER_PAGE)
                    time.sleep(2)  # let the app re-render
                    return True
            except Exception:
                continue
        return False

    def _click_next(self) -> bool:
        """
        Advances the listing by clicking Next.

        The app paginates client-side, so `?pages=N` in the URL is ignored:
        the old scraper's page-2 fetch silently returned page 1 again. A
        click is the only thing that actually moves the listing on.
        """
        from selenium.webdriver.common.by import By

        for button in self._driver.find_elements(By.TAG_NAME, "button"):
            try:
                if button.text.strip().lower() != "next":
                    continue
                if not button.is_enabled() or button.get_attribute("disabled"):
                    return False
                self._driver.execute_script("arguments[0].click();", button)
                time.sleep(2.5)
                return True
            except Exception:
                continue
        return False

    def scrape(self) -> list[RawUpdate]:
        """
        Loads the notifications listing and walks it until MAX_PAGES pages
        have been read or the pagination runs out.
        """
        results: list[RawUpdate] = []
        seen_urls: set[str] = set()

        self._driver = self._start_browser()
        try:
            url = self._listing_url()
            print(f"[FSSAI] {url}")

            try:
                html = self._render(url)
            except Exception as exc:
                print(f"[FSSAI] render failed: {type(exc).__name__}: {exc}")
                return []

            if self._set_entries_per_page():
                print(f"[FSSAI] showing {self.ENTRIES_PER_PAGE} entries per page")
                html = self._driver.page_source
            else:
                print("[FSSAI] could not raise the page size, using the default")

            for page in range(1, MAX_PAGES + 1):
                items = parse_listing(html, base_url=self.BASE_URL + "/")

                if self.dump:
                    path = self._save_dump("listing", page, html)
                    print(f"[FSSAI]   saved {path.name} ({len(html):,} bytes)")

                if not items:
                    # Name the failure rather than reporting a bare zero.
                    if len(html) < 8000:
                        print(f"[FSSAI]   page {page}: did not render "
                              f"(only {len(html):,} bytes)")
                    else:
                        print(f"[FSSAI]   page {page}: rendered "
                              f"({len(html):,} bytes) but no documents found. "
                              f"Re-run with --dump and inspect the HTML.")
                    break

                new_items = 0
                for item in items:
                    if item.url in seen_urls:
                        continue
                    seen_urls.add(item.url)
                    results.append(
                        RawUpdate(
                            title=item.title,
                            url=item.url,
                            source=self.SOURCE_NAME,
                            raw_text="",
                            scraped_at=datetime.now(timezone.utc),
                            date_str=item.iso_date or item.date_str,
                        )
                    )
                    new_items += 1

                print(f"[FSSAI]   page {page}: {summarise_parse(items)}, "
                      f"{new_items} new")

                if new_items == 0:
                    print("[FSSAI]   nothing new on this page, stopping")
                    break
                if page == MAX_PAGES:
                    break
                if not self._click_next():
                    print("[FSSAI]   no further pages")
                    break
                html = self._driver.page_source
        finally:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None

        if self.max_items is not None and len(results) > self.max_items:
            print(f"[FSSAI] keeping the {self.max_items} most recent of "
                  f"{len(results)} found")
            results = results[: self.max_items]

        if self.fetch_pdfs:
            results = self._enrich(results)

        print(f"[FSSAI] total: {len(results)} items")
        return results

    def _enrich(self, items: list[RawUpdate]) -> list[RawUpdate]:
        """
        Downloads each document and extracts its text. Uses plain HTTP via
        BaseScraper, because the PDFs themselves are served normally; it is
        only the listing pages that need a browser.
        """
        print(f"[FSSAI] fetching text for {len(items)} documents")
        skipped = 0
        failed = 0

        for index, item in enumerate(items, 1):
            if not _looks_like_document(item.url):
                skipped += 1
                continue
            try:
                item.raw_text = self.fetch_pdf_text(item.url) or ""
                if not item.raw_text:
                    failed += 1
            except Exception as exc:
                print(f"[FSSAI]   {index}: PDF failed ({type(exc).__name__}: {exc})")
                item.raw_text = ""
                failed += 1
            if index % 10 == 0:
                print(f"[FSSAI]   {index}/{len(items)}")
            time.sleep(0.5)

        with_text = sum(1 for i in items if i.raw_text)
        print(f"[FSSAI] extracted text from {with_text}/{len(items)}")

        # A bare "0 of 30" hides which of two very different things happened,
        # and the difference decides where to look. This is the line that was
        # missing when ?csrt= tokens made every URL fail the filter: the run
        # looked like a download problem when nothing had been downloaded.
        if skipped:
            print(f"[FSSAI]   {skipped} were not recognised as documents and "
                  f"were never fetched. Check _looks_like_document().")
        if failed:
            print(f"[FSSAI]   {failed} were fetched but yielded no text. "
                  f"Run: python diagnose_pdf.py")
        return items


# --------------------------------------------------------------- probe mode --

def _probe(dump: bool = False) -> None:
    """Runs one page of one category and reports what happened, in detail."""
    print("=" * 72)
    print("  FSSAI scraper probe")
    print("=" * 72)

    scraper = FSSAIScraper(fetch_pdfs=False, dump=dump)
    try:
        scraper._driver = scraper._start_browser()
    except RuntimeError as exc:
        print(f"\n  {exc}\n")
        return

    url = scraper._listing_url()
    print(f"\n  loading {url}")
    try:
        html = scraper._render(url)
        if scraper._set_entries_per_page():
            print(f"  raised page size to {scraper.ENTRIES_PER_PAGE} entries")
            html = scraper._driver.page_source
    finally:
        try:
            scraper._driver.quit()
        except Exception:
            pass

    print(f"  received {len(html):,} bytes of rendered HTML")

    if dump:
        path = scraper._save_dump("probe", 1, html)
        print(f"  saved to {path}")

    items = parse_listing(html, base_url=scraper.BASE_URL + "/")
    print(f"  {summarise_parse(items)}\n")

    for item in items[:10]:
        print(f"    {item.iso_date or '(no date)':12} {item.title[:66]}")
        print(f"    {'':12} {item.url[:88]}")

    if not items:
        print("  Nothing parsed. If the byte count above is small the page")
        print("  did not render; if it is large the layout changed and the")
        print("  saved HTML will show what it looks like now. Re-run with")
        print("  --dump and inspect backend/diagnostics/.")
    print()


if __name__ == "__main__":
    _probe(dump="--dump" in sys.argv)
