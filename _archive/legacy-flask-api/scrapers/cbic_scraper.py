"""
cbic_scraper.py — Scraper for CBIC CGST Circulars (cbic.gov.in)

How it works:
  1. Hits the CBIC CGST circulars listing page — static HTML.
  2. Finds all anchor tags whose href ends in .pdf (each = one circular).
  3. Uses the link text as the title; downloads and extracts PDF text.
  4. Falls back to the filename if link text is too short.
  Legal: CBIC notifications are statutory government publications — public domain.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class CBICScraper(BaseScraper):
    SOURCE_NAME = "CBIC"
    BASE_URL = "https://www.cbic.gov.in"
    CIRCULARS_URL = "https://www.cbic.gov.in/htdocs-cbec/gst/cgst-circular"

    def scrape(self) -> list[RawUpdate]:
        print(f"[CBIC] Scraping {self.CIRCULARS_URL}")
        resp = self.safe_get(self.CIRCULARS_URL)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        # CBIC lists all circulars as direct PDF links on the page
        # We find every <a> tag whose href points to a .pdf file
        pdf_links = soup.find_all("a", href=lambda h: h and h.lower().endswith(".pdf"))

        if not pdf_links:
            print("[CBIC] No PDF links found — page structure may have changed")
            return []

        for link in pdf_links[:30]:  # Latest 30 circulars
            try:
                title = link.get_text(strip=True)
                href = link.get("href", "")
                full_url = href if href.startswith("http") else self.BASE_URL + href

                # If the link text is too short, derive a title from the filename
                if len(title) < 5:
                    title = href.split("/")[-1].replace(".pdf", "").replace("-", " ").title()

                raw_text = self.fetch_pdf_text(full_url)
                time.sleep(2)

                results.append(RawUpdate(
                    title=title,
                    url=full_url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text or title,
                    scraped_at=datetime.utcnow(),
                ))

            except Exception as e:
                print(f"[CBIC] Error: {e}")
                continue

        print(f"[CBIC] Found {len(results)} circulars")
        return results
