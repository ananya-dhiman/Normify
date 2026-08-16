"""
epf_scraper.py — Scraper for EPFO Circulars (epfindia.gov.in)

How it works:
  1. Hits the EPFO circulars/notifications page — static HTML.
  2. Finds list items inside panel-body divs (Bootstrap accordion layout).
  3. Extracts title and link from each list item's anchor tag.
  4. Downloads PDF text when the link points to a PDF document.
  Legal: EPFO circulars are public regulatory documents from a statutory body.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class EPFScraper(BaseScraper):
    SOURCE_NAME = "EPF"
    BASE_URL = "https://www.epfindia.gov.in"
    CIRCULARS_URL = "https://www.epfindia.gov.in/site_en/Circulars.php"

    def scrape(self) -> list[RawUpdate]:
        print(f"[EPF] Scraping {self.CIRCULARS_URL}")
        resp = self.safe_get(self.CIRCULARS_URL)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        # EPFO uses Bootstrap accordion panels — each section is a panel-body
        # Each li inside panel-body is one circular
        items = soup.select("div.panel-body ul li")

        # Fallback: try any list item with an anchor
        if not items:
            items = soup.select("ul.list-group li")

        if not items:
            print("[EPF] No items found — trying generic link search")
            items = soup.find_all("a", href=lambda h: h and ".pdf" in h.lower())
            for link in items[:20]:
                title = link.get_text(strip=True)
                href = link.get("href", "")
                if len(title) < 5:
                    continue
                full_url = href if href.startswith("http") else self.BASE_URL + href
                results.append(RawUpdate(
                    title=title, url=full_url, source=self.SOURCE_NAME,
                    raw_text=title, scraped_at=datetime.utcnow(),
                ))
            return results

        for item in items[:30]:  # Latest 30
            try:
                link_tag = item.find("a")
                if not link_tag:
                    continue

                title = link_tag.get_text(strip=True)
                href = link_tag.get("href", "")

                if not title or len(title) < 5:
                    continue

                full_url = href if href.startswith("http") else self.BASE_URL + href

                raw_text = self.fetch_pdf_text(full_url) if full_url.lower().endswith(".pdf") else title
                time.sleep(2)

                results.append(RawUpdate(
                    title=title,
                    url=full_url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text or title,
                    scraped_at=datetime.utcnow(),
                ))

            except Exception as e:
                print(f"[EPF] Item error: {e}")
                continue

        print(f"[EPF] Found {len(results)} items")
        return results
