"""
mca_scraper.py — Ministry of Corporate Affairs.

MCA is the most defensive of the three portals. The previous version of this
file documented why, and the reasons still hold:

  - the notification and circular listings are rendered by JavaScript, so a
    plain HTTP client receives a shell with no content in it;
  - the server returns 403 to many endpoints even with full browser headers;
  - the RSS feed returns 403 as well.

It fell back to the Internet Archive's CDX API, which works and is
defensible, but returns snapshots that lag the live portal by weeks. For a
compliance tool that is the wrong trade: a filing deadline that surfaces
three weeks late has already been missed.

This version drives a real browser instead, the same approach that fixed
FSSAI when it became a React app. The parsing is shared with the other
portals (listing_parse.py) because nothing about reading a list of
notifications is MCA-specific, and the browser setup is shared too
(browser.py).

If MCA blocks headless Chrome, that is a real finding and this scraper says
so rather than returning an empty list that looks like a quiet week. Run
`python diagnose_scraper.py mca` to see which of the two is happening.

Legal: MCA notifications and circulars are public-domain government
publications.

Usage
    python scrapers/mca_scraper.py            # probe one listing
    python scrapers/mca_scraper.py --dump     # and save the rendered HTML
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):  # run as a script, not imported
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

RENDER_TIMEOUT = 30          # MCA is slower to render than FSSAI
MAX_PAGES = 2


class MCAScraper(BaseScraper):
    SOURCE_NAME = "MCA"
    BASE_URL = "https://www.mca.gov.in"

    # MCA splits what Normify cares about across several listings, and the
    # rulebook's MCA obligations (AOC-4, MGT-7, DIR-3 KYC, DPT-3, MSME-1)
    # are affected by all of them: a circular changes a due date, a
    # notification changes a form, a press release announces an extension.
    # Each is tried in turn and whatever renders is used.
    # Taken from the "View All" links on the MCA home page, not inferred.
    # The previous set was built by pattern-matching an old URL and every
    # path in it 404'd; MCA serves its home page for unknown paths rather
    # than an error, so the scraper parsed the home page highlights widget
    # and reported seven items three times over. Nothing in the output said
    # anything was wrong.
    LISTINGS = [
        ("whats-new",
         "/content/mca/global/en/notifications-tender/whats-new.html"),
        ("notices-circulars",
         "/content/mca/global/en/notifications-tender/notices-circulars.html"),
        ("circulars",
         "/content/mca/global/en/notifications-tender/circulars.html"),
        ("updates",
         "/content/mca/global/en/notifications-tender/news-updates/"
         "updates.html"),
    ]

    def __init__(self, fetch_pdfs: bool = True, dump: bool = False,
                 max_items: int | None = None):
        super().__init__()
        self.fetch_pdfs = fetch_pdfs
        self.dump = dump
        self.max_items = max_items
        self._driver = None

    # ---------------------------------------------------------- scraping --
    def scrape(self) -> list[RawUpdate]:
        results: list[RawUpdate] = []
        seen_urls: set[str] = set()
        rendered_something = False

        self._driver = start_browser(self.SOURCE_NAME)
        try:
            for label, path in self.LISTINGS:
                url = f"{self.BASE_URL}{path}"
                print(f"[MCA] {url}")

                try:
                    html = render(self._driver, url, timeout=RENDER_TIMEOUT)
                except Exception as exc:  # noqa: BLE001
                    print(f"[MCA]   {label}: could not load "
                          f"({type(exc).__name__}: {exc})")
                    continue

                # MCA answers an unknown path with its home page rather than
                # a 404 page, so the only way to know the URL was wrong is to
                # ask the browser where it ended up. Without this check a
                # dead URL parses cleanly and reports items that belong to a
                # different page entirely.
                landed = self._driver.current_url
                if landed.rstrip("/") != url.rstrip("/"):
                    print(f"[MCA]   {label}: redirected to {landed}")
                    print(f"[MCA]   the URL does not exist; skipping so the "
                          f"home page is not parsed as a listing")
                    continue

                if self.dump:
                    saved = save_dump(self.SOURCE_NAME, label, 1, html)
                    print(f"[MCA]   saved {saved.name} ({len(html):,} bytes)")

                items = parse_listing(html, base_url=self.BASE_URL + "/")

                if not items:
                    # Name the failure. A bare zero cannot be acted on, and
                    # these three causes need three different fixes.
                    if len(html) < 8000:
                        print(f"[MCA]   {label}: did not render "
                              f"({len(html):,} bytes). JavaScript blocked, "
                              f"or MCA refused this client.")
                    elif self._looks_blocked(html):
                        print(f"[MCA]   {label}: served a block or access "
                              f"page rather than the listing.")
                    else:
                        print(f"[MCA]   {label}: rendered "
                              f"({len(html):,} bytes) but no documents "
                              f"found. Re-run with --dump and inspect.")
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

                print(f"[MCA]   {label}: {summarise_parse(items)}, "
                      f"{new_items} new")
                time.sleep(1.0)  # polite gap between listings
        finally:
            quit_quietly(self._driver)
            self._driver = None

        if not rendered_something:
            # Distinguished from "found nothing" deliberately. The scheduler
            # records these differently, and only one of them means the
            # portal has changed.
            raise RuntimeError(
                "MCA returned no usable listing from any of "
                f"{len(self.LISTINGS)} pages. The portal may be blocking "
                f"headless Chrome. Diagnose with: "
                f"python diagnose_scraper.py mca --dump"
            )

        results.sort(key=lambda r: r.date_str or "", reverse=True)

        if self.max_items is not None and len(results) > self.max_items:
            print(f"[MCA] keeping the {self.max_items} most recent of "
                  f"{len(results)} found")
            results = results[: self.max_items]

        if self.fetch_pdfs:
            results = self._enrich(results)

        print(f"[MCA] total: {len(results)} items")
        return results

    @staticmethod
    def _looks_blocked(html: str) -> bool:
        lowered = html.lower()
        return any(marker in lowered for marker in (
            "access denied", "forbidden", "captcha", "are you a human",
            "request blocked", "not authorized",
        ))

    def _enrich(self, items: list[RawUpdate]) -> list[RawUpdate]:
        """Downloads each document and extracts its text."""
        print(f"[MCA] fetching text for {len(items)} documents")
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
                print(f"[MCA]   {index}: PDF failed "
                      f"({type(exc).__name__}: {exc})")
                item.raw_text = ""
                failed += 1
            if index % 10 == 0:
                print(f"[MCA]   {index}/{len(items)}")
            time.sleep(0.5)

        with_text = sum(1 for i in items if i.raw_text)
        print(f"[MCA] extracted text from {with_text}/{len(items)}")
        if skipped:
            print(f"[MCA]   {skipped} were not recognised as documents and "
                  f"were never fetched.")
        if failed:
            print(f"[MCA]   {failed} were fetched but yielded no text. "
                  f"Run: python diagnose_pdf.py --portal MCA")
        return items


# --------------------------------------------------------------- probe ----
def _probe(dump: bool = False) -> None:
    """Runs the listings once and reports what happened, in detail."""
    print("\nMCA probe\n")
    scraper = MCAScraper(fetch_pdfs=False, dump=dump)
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