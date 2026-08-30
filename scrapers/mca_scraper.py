"""
mca_scraper.py — Scraper for Ministry of Corporate Affairs (mca.gov.in)

Supports:
  1. Live headless browser scrape of MCA News & Updates / Circulars.
  2. Official MCA V3 REST API (if MCA_API_KEY environment variable is set).
  3. Wayback Machine CDX Public API (fallback for historical and archive indexing).

Integrates with the pdf_extract cascade to download and parse circular PDFs.
"""

import os
import re
import time
from datetime import datetime, timezone
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class MCAScraper(BaseScraper):
    SOURCE_NAME = "MCA"
    BASE_URL = "https://www.mca.gov.in"
    NEWS_URL = "https://www.mca.gov.in/content/mca/global/en/home.html"
    NOTIFICATIONS_URL = "https://www.mca.gov.in/content/mca/global/en/acts-rules/ebooks/notifications.html"
    CIRCULARS_URL = "https://www.mca.gov.in/content/mca/global/en/acts-rules/ebooks/circulars.html"

    MCA_API_KEY = os.getenv("MCA_API_KEY", "")
    MCA_API_BASE = "https://api.mca.gov.in/public/v3"
    CDX_API = "http://web.archive.org/cdx/search/cdx"

    CDX_QUERIES = [
        "mca.gov.in/Ministry/pdf/*",
        "mca.gov.in/content/mca/global/en/notifications-tender/news-updates/*",
    ]

    def scrape(self) -> list[RawUpdate]:
        print("[MCA] Starting MCA Scraper...")
        
        # 1. Try Official API if API key is provided
        if self.MCA_API_KEY:
            api_results = self._scrape_via_official_api()
            if api_results:
                return api_results
            print("[MCA] Official API returned 0 — trying live portal scrape...")

        # 2. Try live portal headless scrape
        portal_results = self._scrape_via_portal()
        if portal_results:
            return portal_results
        
        # 3. Fallback to Wayback CDX API
        print("[MCA] Portal returned 0 — falling back to Wayback Machine CDX API...")
        return self._scrape_via_wayback()

    def _scrape_via_portal(self) -> list[RawUpdate]:
        """Scrape live MCA homepage news / notifications with headless browser."""
        results: list[RawUpdate] = []
        driver = None
        seen_urls = set()

        try:
            driver = self.get_webdriver()
            driver.set_page_load_timeout(35)
            
            print(f"[MCA] Loading {self.NEWS_URL}...")
            driver.get(self.NEWS_URL)
            time.sleep(8)

            soup = BeautifulSoup(driver.page_source, "html.parser")
            
            # Find news / notifications links
            for item in soup.find_all(["li", "div", "a", "p"]):
                link = item if item.name == "a" else item.find("a")
                if not link or not link.get("href"):
                    continue
                
                href = link["href"]
                if not any(k in href.lower() for k in ["pdf", "notification", "circular", "news"]):
                    continue

                abs_url = href if href.startswith("http") else f"{self.BASE_URL}{href}"
                if abs_url in seen_urls:
                    continue
                seen_urls.add(abs_url)

                title = link.get_text(strip=True) or item.get_text(strip=True)
                title = re.sub(r"\s+", " ", title).strip()
                if len(title) < 6:
                    continue

                results.append(RawUpdate(
                    title=f"MCA: {title[:280]}",
                    url=abs_url,
                    source=self.SOURCE_NAME,
                    raw_text=title,
                    scraped_at=datetime.now(timezone.utc),
                    date_str="2025-2026",
                ))

            # Enrich with PDF text if available
            for r in results[:15]:
                if ".pdf" in r.url.lower():
                    ext_res = self.fetch_pdf(r.url)
                    r.extraction_method = ext_res.method
                    r.extraction_quality = ext_res.quality
                    r.extraction_words = ext_res.word_count
                    if ext_res.text:
                        r.raw_text = ext_res.text
                    time.sleep(0.5)

        except Exception as e:
            print(f"[MCA] Portal scrape error: {e}")
        finally:
            if driver:
                driver.quit()

        print(f"[MCA] Live portal found {len(results)} items.")
        return results

    def _scrape_via_official_api(self) -> list[RawUpdate]:
        """Use MCA V3 REST API."""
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
                url = item.get("pdf_url", item.get("url", ""))
                title = item.get("title", item.get("subject", ""))
                raw_text = item.get("subject", title)

                update = RawUpdate(
                    title=title,
                    url=url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text,
                    scraped_at=datetime.now(timezone.utc),
                    date_str=str(item.get("date", item.get("published_at", ""))),
                )
                if ".pdf" in url.lower():
                    res = self.fetch_pdf(url)
                    update.extraction_method = res.method
                    update.extraction_quality = res.quality
                    update.extraction_words = res.word_count
                    if res.text:
                        update.raw_text = res.text

                results.append(update)

            print(f"[MCA V3 API] Found {len(results)} circulars")
            return results

        except Exception as e:
            print(f"[MCA V3 API] Error: {e}")
            return []

    def _scrape_via_wayback(self) -> list[RawUpdate]:
        """Query Wayback Machine CDX API."""
        import requests as req

        print("[MCA] Querying Wayback Machine CDX API...")
        all_results = []
        seen_urls = set()

        for pattern in self.CDX_QUERIES:
            params = {
                "url": pattern,
                "output": "json",
                "fl": "timestamp,original,statuscode,mimetype",
                "filter": "statuscode:200",
                "limit": 15,
                "from": "20240101",
                "collapse": "urlkey",
            }
            try:
                resp = req.get(self.CDX_API, params=params, timeout=20)
                if resp.status_code != 200:
                    continue
                rows = resp.json()
                if not rows or len(rows) < 2:
                    continue

                header = rows[0]
                for row in rows[1:]:
                    row_dict = dict(zip(header, row))
                    original_url = row_dict.get("original", "")
                    timestamp = row_dict.get("timestamp", "")
                    mimetype = row_dict.get("mimetype", "")

                    if not original_url or "mca.gov.in" not in original_url or original_url in seen_urls:
                        continue
                    seen_urls.add(original_url)

                    filename = original_url.rstrip("/").split("/")[-1]
                    title = filename.replace("-", " ").replace("_", " ").replace(".pdf", "").strip()
                    if not title or len(title) < 3:
                        title = f"MCA Notification ({timestamp[:8]})"

                    wayback_raw_url = f"https://web.archive.org/web/{timestamp}if_/{original_url}"
                    is_pdf = ("pdf" in mimetype.lower() or original_url.lower().endswith(".pdf"))

                    date_str = f"{timestamp[:4]}-{timestamp[4:6]}-{timestamp[6:8]}" if len(timestamp) >= 8 else ""

                    update = RawUpdate(
                        title=f"MCA: {title}",
                        url=original_url,
                        source=self.SOURCE_NAME,
                        raw_text=title,
                        scraped_at=datetime.now(timezone.utc),
                        date_str=date_str,
                    )

                    if is_pdf:
                        ext_res = self.fetch_pdf(wayback_raw_url)
                        update.extraction_method = ext_res.method
                        update.extraction_quality = ext_res.quality
                        update.extraction_words = ext_res.word_count
                        if ext_res.text:
                            update.raw_text = ext_res.text

                    all_results.append(update)
                    time.sleep(1)

            except Exception as e:
                print(f"[MCA CDX] Pattern {pattern} error: {e}")

        print(f"[MCA CDX] Extracted {len(all_results)} items.")
        return all_results