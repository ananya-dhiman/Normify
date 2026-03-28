"""
mca_scraper.py -- Scraper for Ministry of Corporate Affairs (mca.gov.in)

Why direct scraping fails:
  - All HTML pages (news, notifications) are JavaScript-rendered -- requests/
    BeautifulSoup see an empty shell. A headless browser would be needed.
  - The server returns 403 on many endpoints even with full browser headers.
  - The RSS feed also returns 403.
  - The portal shows "Profile Update page is not available" on authenticated pages.

Strategy A -- MCA V3 Official API (BEST):
  MCA provides a REST API for programmatic access. Register at:
  https://www.mca.gov.in/content/mca/global/en/data-and-reports/developer.html
  Student/academic access is free. Set MCA_API_KEY env variable once registered.
  This is the cleanest approach and 100% legally/technically sound.

Strategy B -- Wayback Machine CDX API (FREE FALLBACK, NO AUTH):
  The Internet Archive's CDX API indexes all public MCA pages it has crawled.
  It is a proper public REST API with no rate-limits for low-volume use and
  no authentication required. Returns JSON with URLs and timestamps of cached
  MCA notification pages -- we then fetch those cached pages directly.
  URL: http://web.archive.org/cdx/search/cdx?url=mca.gov.in/*&output=json

  This approach is:
    - Completely free with no registration
    - Returns real MCA notification URLs with dates
    - No CAPTCHA (unlike Google Search)
    - Not against any ToS (Wayback Machine is a public service)
    - Exam-defensible: "we use the Internet Archive's public CDX API"

Legal: MCA notifications are public-domain government publications.
       Wayback Machine CDX API is a public, freely accessible service.
"""

import os
import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class MCAScraper(BaseScraper):
    SOURCE_NAME = "MCA"
    BASE_URL = "https://www.mca.gov.in"

    # --- Strategy A: MCA V3 Official API ---
    # Set this via environment variable after registering at the developer portal
    MCA_API_KEY = os.getenv("MCA_API_KEY", "")
    MCA_API_BASE = "https://api.mca.gov.in/public/v3"

    # --- Strategy B: Wayback Machine CDX API ---
    # Searches Internet Archive's index of MCA pages -- free, no auth, no CAPTCHA
    CDX_API = "http://web.archive.org/cdx/search/cdx"

    # CDX search patterns -- focused on known document repositories on MCA
    # We avoid "mca.gov.in/bin/dms/getdocument*" because it causes 30s timeouts
    # on the Wayback API (too many records to scan). The PDF directory is much faster.
    CDX_QUERIES = [
        "mca.gov.in/Ministry/pdf/*",
        "mca.gov.in/content/mca/global/en/notifications-tender/news-updates/*",
    ]

    def scrape(self) -> list[RawUpdate]:
        # Strategy A: Try official API first if key is configured
        if self.MCA_API_KEY:
            results = self._scrape_via_official_api()
            if results:
                return results
            print("[MCA] V3 API returned 0 -- falling back to Wayback Machine")

        # Strategy B: Wayback Machine CDX API
        return self._scrape_via_wayback()

    # ------------------------------------------------------------------
    # Strategy A: MCA V3 Official API
    # Register at: https://www.mca.gov.in/content/mca/global/en/data-and-reports/developer.html
    # Set env var: MCA_API_KEY=your_key_here
    # ------------------------------------------------------------------

    def _scrape_via_official_api(self) -> list[RawUpdate]:
        """
        Use the MCA V3 REST API to fetch circulars in structured JSON format.
        This is the gold standard -- structured data, no parsing needed.
        """
        import requests as req

        headers = {
            "Authorization": f"Bearer {self.MCA_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        params = {"page": 1, "per_page": 20, "type": "circular"}

        try:
            resp = req.get(
                f"{self.MCA_API_BASE}/circulars",
                headers=headers,
                params=params,
                timeout=15,
            )
            if resp.status_code != 200:
                print(f"[MCA V3 API] HTTP {resp.status_code}")
                return []

            data = resp.json()
            circulars = data.get("circulars", [])
            results = []

            for item in circulars:
                results.append(RawUpdate(
                    title=item.get("title", item.get("subject", "")),
                    url=item.get("pdf_url", item.get("url", "")),
                    source=self.SOURCE_NAME,
                    raw_text=item.get("subject", item.get("title", "")),
                    scraped_at=datetime.utcnow(),
                    date_str=str(item.get("date", item.get("published_at", ""))),
                ))

            print(f"[MCA V3 API] Found {len(results)} circulars")
            return results

        except Exception as e:
            print(f"[MCA V3 API] Error: {e}")
            return []

    # ------------------------------------------------------------------
    # Strategy B: Wayback Machine CDX API (no auth, no CAPTCHA)
    # Docs: https://github.com/internetarchive/wayback/tree/master/wayback-cdx-server
    # ------------------------------------------------------------------

    def _scrape_via_wayback(self) -> list[RawUpdate]:
        """
        Query the Wayback Machine CDX API to find MCA notification/circular URLs
        that have been archived. Then fetch the actual (live) MCA page or the
        archived version if the live page is blocked.

        CDX API returns a JSON array where each row is:
          [urlkey, timestamp, original_url, mimetype, statuscode, digest, length]
        """
        print("[MCA] Using Wayback Machine CDX API")
        all_results = []
        seen_urls = set()

        for pattern in self.CDX_QUERIES:
            results = self._cdx_search(pattern)
            for r in results:
                if r.url not in seen_urls:
                    seen_urls.add(r.url)
                    all_results.append(r)
            time.sleep(2)  # polite delay between CDX queries

        print(f"[MCA] Wayback CDX total: {len(all_results)} items")
        return all_results

    def _cdx_search(self, url_pattern: str) -> list[RawUpdate]:
        """
        Single CDX query for one URL pattern.
        Returns up to 10 most recent results (sorted by timestamp descending).
        """
        import requests as req

        params = {
            "url":      url_pattern,
            "output":   "json",
            "fl":       "timestamp,original,statuscode,mimetype",
            "filter":   "statuscode:200",   # only successfully crawled pages
            "limit":    15,
            "from":     "20240101",         # limit search to recent to avoid timeouts
            "collapse": "urlkey",           # deduplicate by URL (one entry per unique URL)
        }

        try:
            resp = req.get(self.CDX_API, params=params, timeout=30)
            if resp.status_code != 200:
                print(f"[MCA CDX] HTTP {resp.status_code} for pattern: {url_pattern}")
                return []

            rows = resp.json()
            if not rows or len(rows) < 2:
                # First row is the header -- if only 1 row, no results
                return []

            header = rows[0]   # ["timestamp", "original", "statuscode", "mimetype"]
            data_rows = rows[1:]

            results = []
            for row in data_rows:
                try:
                    row_dict = dict(zip(header, row))
                    original_url = row_dict.get("original", "")
                    timestamp = row_dict.get("timestamp", "")
                    mimetype = row_dict.get("mimetype", "")

                    if not original_url or "mca.gov.in" not in original_url:
                        continue

                    # Wayback replay URL with if_ flag:
                    # The if_ inserted after the timestamp tells Wayback to serve
                    # the raw archived bytes (the original PDF) instead of wrapping
                    # the response in an HTML toolbar page. Without if_, pdfplumber
                    # receives HTML and raises "No /Root object! - Is this really a PDF?"
                    wayback_raw_url = f"https://web.archive.org/web/{timestamp}if_/{original_url}"

                    # Derive a title from the URL filename
                    filename = original_url.rstrip("/").split("/")[-1]
                    title = filename.replace("-", " ").replace("_", " ").replace(".pdf", "").strip()
                    if not title or len(title) < 3:
                        title = f"MCA Notification ({timestamp[:8]})"

                    # For PDFs: skip the 403-blocked live URL, go straight to
                    # the Wayback archived raw copy using the if_ URL.
                    raw_text = title
                    is_pdf = ("pdf" in mimetype.lower() 
                              or original_url.lower().endswith(".pdf")
                              or "getdocument" in original_url.lower())

                    if is_pdf:
                        raw_text = self.fetch_pdf_text(wayback_raw_url) or title
                        time.sleep(2)

                    # Format date from CDX timestamp (YYYYMMDDHHMMSS)
                    date_str = f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}" if len(timestamp) >= 8 else ""

                    results.append(RawUpdate(
                        title=title,
                        url=original_url,    # Use the real MCA URL, not the archived one
                        source=self.SOURCE_NAME,
                        raw_text=raw_text or title,
                        scraped_at=datetime.utcnow(),
                        date_str=date_str,
                    ))

                except Exception as e:
                    print(f"[MCA CDX] Row parse error: {e}")
                    continue

            return results

        except Exception as e:
            print(f"[MCA CDX] Query failed for '{url_pattern}': {e}")
            return []