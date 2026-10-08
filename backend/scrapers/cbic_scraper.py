"""
cbic_scraper.py — Central Board of Indirect Taxes and Customs (GST).

Rewritten for three reasons, each of which was costing real data.

1. CBIC moved. The circular and notification listings now live on
   taxinformation.cbic.gov.in, which is a single-page application; the old
   www.cbic.gov.in/htdocs-cbec/gst/* paths are legacy. The previous version
   pointed at the legacy path with a plain HTTP client, which is the exact
   shape of failure FSSAI had: a request that succeeds and returns nothing
   worth parsing.

2. It matched links with href.endswith(".pdf"). That is the bug that made
   FSSAI extract text from 0 of 30 documents, because portals append query
   tokens and a suffix test then fails on every URL.

3. It extracted no dates at all. Every CBIC row therefore had a null
   published_at, which silently excluded it from the digest window, from
   "most recent" in --stats, and from any due-date reasoning. A circular
   with no date is nearly useless to a compliance tool: "GSTR-3B has been
   extended" means nothing without knowing when it was said.

HTTP is tried first and the browser only if that returns nothing worth
parsing. Some CBIC pages are still served as static HTML, and starting
Chrome for those would be a waste.

Legal: CBIC circulars and notifications are statutory government
publications in the public domain.

Usage
    python scrapers/cbic_scraper.py            # probe
    python scrapers/cbic_scraper.py --dump     # and save rendered HTML
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scrapers.base_scraper import BaseScraper, RawUpdate  # noqa: E402
from scrapers.browser import (  # noqa: E402
    quit_quietly,
    render,
    save_dump,
    start_browser,
)
from scrapers.listing_parse import (
    is_fetchable_document,
    parse_listing,
    summarise_parse,
)  # noqa: E402

RENDER_TIMEOUT = 30
MIN_USABLE_HTML = 8000   # below this, nothing rendered


class CBICScraper(BaseScraper):
    SOURCE_NAME = "CBIC"
    BASE_URL = "https://www.cbic.gov.in"

    # Current listings first, legacy paths after. The legacy ones are kept
    # because they are still reachable and still carry older circulars, and
    # because if the new portal changes again they are the fallback that
    # keeps the crawl alive.
    # Routes and tax IDs come from the portal's own menu endpoint,
    # /api/cbicmenumsts, rather than from guesswork: GST is taxId 1000001
    # and Customs 1000002, and the circulars route is "explore-circulars",
    # plural. The singular spelling I used first returned a 46 KB Angular
    # shell with no content in it, which looks exactly like a portal that
    # has stopped publishing.
    GST_TAX_ID = 1000001

    LISTINGS = [
        ("gst-circulars",
         "https://taxinformation.cbic.gov.in/content-page/explore-circulars"),
        ("gst-notifications",
         "https://taxinformation.cbic.gov.in/content-page/explore-notification"),
        ("legacy-cgst-circulars",
         "https://www.cbic.gov.in/htdocs-cbec/gst/cgst-circular"),
    ]

    def __init__(self, fetch_pdfs: bool = True, dump: bool = False,
                 max_items: int | None = None):
        super().__init__()
        self.fetch_pdfs = fetch_pdfs
        self.dump = dump
        self.max_items = max_items
        self._driver = None

    # ------------------------------------------------------------ fetch ---
    def _fetch_html(self, label: str, url: str) -> tuple[str, str]:
        """
        Returns (html, how). Plain HTTP first; the browser only if that
        produced nothing worth parsing, so Chrome is not started for pages
        that are still static.
        """
        resp = self.safe_get(url)
        html = resp.text if resp is not None else ""

        if html and len(html) >= MIN_USABLE_HTML and parse_listing(
                html, base_url=self.BASE_URL + "/"):
            return html, "http"

        if self._driver is None:
            print(f"[CBIC]   {label}: static HTML had nothing, starting Chrome")
            self._driver = start_browser(self.SOURCE_NAME)

        try:
            html = render(self._driver, url, timeout=RENDER_TIMEOUT)
            landed = self._driver.current_url
            if landed.rstrip("/") != url.rstrip("/"):
                # Worth printing rather than silently accepting. An SPA that
                # redirects an unknown route to its own home page returns a
                # perfectly valid, perfectly irrelevant document.
                print(f"[CBIC]   {label}: redirected to {landed}")
            return html, "browser"
        except Exception as exc:  # noqa: BLE001
            print(f"[CBIC]   {label}: render failed "
                  f"({type(exc).__name__}: {exc})")
            return html, "failed"

    # ----------------------------------------------------------- scrape ---
    def scrape(self) -> list[RawUpdate]:
        results: list[RawUpdate] = []
        seen_urls: set[str] = set()
        rendered_something = False

        try:
            for label, url in self.LISTINGS:
                print(f"[CBIC] {url}")
                html, how = self._fetch_html(label, url)

                if self.dump and html:
                    saved = save_dump(self.SOURCE_NAME, label, 1, html)
                    print(f"[CBIC]   saved {saved.name} "
                          f"({len(html):,} bytes, via {how})")

                items = parse_listing(html, base_url=self.BASE_URL + "/")

                if not items:
                    if not html:
                        print(f"[CBIC]   {label}: no response at all")
                    elif len(html) < MIN_USABLE_HTML:
                        print(f"[CBIC]   {label}: did not render "
                              f"({len(html):,} bytes via {how})")
                    else:
                        print(f"[CBIC]   {label}: rendered "
                              f"({len(html):,} bytes via {how}) but no "
                              f"documents found. Re-run with --dump.")
                    continue

                rendered_something = True
                new_items = 0
                for item in items:
                    if item.url in seen_urls:
                        continue
                    seen_urls.add(item.url)
                    results.append(RawUpdate(
                        title=item.title,
                        url=item.url,
                        source=self.SOURCE_NAME,
                        raw_text="",
                        scraped_at=datetime.now(timezone.utc),
                        date_str=item.iso_date or item.date_str,
                    ))
                    new_items += 1

                print(f"[CBIC]   {label}: {summarise_parse(items)}, "
                      f"{new_items} new (via {how})")
                time.sleep(1.0)
        finally:
            if self._driver is not None:
                quit_quietly(self._driver)
                self._driver = None

        if not rendered_something:
            raise RuntimeError(
                f"CBIC returned no usable listing from any of "
                f"{len(self.LISTINGS)} pages. Diagnose with: "
                f"python diagnose_scraper.py cbic --dump"
            )

        results.sort(key=lambda r: r.date_str or "", reverse=True)

        if self.max_items is not None and len(results) > self.max_items:
            print(f"[CBIC] keeping the {self.max_items} most recent of "
                  f"{len(results)} found")
            results = results[: self.max_items]

        if self.fetch_pdfs:
            results = self._enrich(results)

        print(f"[CBIC] total: {len(results)} items")
        return results

    def _enrich(self, items: list[RawUpdate]) -> list[RawUpdate]:
        print(f"[CBIC] fetching text for {len(items)} documents")
        skipped = failed = 0

        for index, item in enumerate(items, 1):
            if not is_fetchable_document(item.url):
                skipped += 1
                continue
            try:
                item.raw_text = self.fetch_pdf_text(item.url) or ""
                if not item.raw_text:
                    failed += 1
            except Exception as exc:  # noqa: BLE001
                print(f"[CBIC]   {index}: PDF failed "
                      f"({type(exc).__name__}: {exc})")
                item.raw_text = ""
                failed += 1
            if index % 10 == 0:
                print(f"[CBIC]   {index}/{len(items)}")
            time.sleep(0.5)

        with_text = sum(1 for i in items if i.raw_text)
        print(f"[CBIC] extracted text from {with_text}/{len(items)}")
        if skipped:
            print(f"[CBIC]   {skipped} were not recognised as documents.")
        if failed:
            print(f"[CBIC]   {failed} were fetched but yielded no text. "
                  f"Run: python diagnose_pdf.py --portal CBIC")
        return items


def _probe(dump: bool = False) -> None:
    print("\nCBIC probe\n")
    scraper = CBICScraper(fetch_pdfs=False, dump=dump)
    try:
        items = scraper.scrape()
    except RuntimeError as exc:
        print(f"\n{exc}\n")
        return

    print(f"\n{len(items)} items\n")
    for item in items[:12]:
        print(f"  {item.date_str or '?':<12} {item.title[:68]}")
        print(f"               {item.url[:88]}")
    if len(items) > 12:
        print(f"  ... and {len(items) - 12} more")
    print()


if __name__ == "__main__":
    _probe(dump="--dump" in sys.argv)