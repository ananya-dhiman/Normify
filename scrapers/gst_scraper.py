"""
gst_scraper.py — Scraper for GST Portal notifications (gst.gov.in)

How it works:
  1. Hits the GST notifications listing page — static HTML table with pagination.
  2. Loops through pages 1–3 to get the most recent notifications.
  3. Parses each table row: notification number, subject, date, PDF download link.
  4. Downloads PDF text for each found link.
  Legal: GST circulars and rate notifications are public regulatory documents.
  NOTE: Only scrapes the public notifications page — never the taxpayer login portal.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class GSTScraper(BaseScraper):
    SOURCE_NAME = "GST"
    BASE_URL = "https://www.gst.gov.in"
    NOTIF_BASE = "https://www.gst.gov.in/newsandupdates/notification"

    def scrape(self) -> list[RawUpdate]:
        all_results = []
        # Iterate first 3 pages of notifications
        for page_num in range(1, 4):
            print(f"[GST] Scraping page {page_num}")
            page_results = self._scrape_page(page_num)
            all_results.extend(page_results)
            if not page_results:
                break  # No more pages
            time.sleep(2)

        print(f"[GST] Total found: {len(all_results)}")
        return all_results

    def _scrape_page(self, page: int) -> list[RawUpdate]:
        url = f"{self.NOTIF_BASE}?page={page}"
        resp = self.safe_get(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")

        # GST portal uses a Bootstrap-style <table> for listing notifications
        table = soup.find("table", class_="table")
        if not table:
            print(f"[GST] No table found on page {page} — layout may have changed")
            return []

        tbody = table.find("tbody")
        rows = tbody.find_all("tr") if tbody else []
        results = []

        for row in rows:
            cols = row.find_all("td")
            if len(cols) < 3:
                continue

            try:
                # Typical columns: Sr.No | Notification No. | Subject | Date | Download
                notif_no = cols[1].get_text(strip=True) if len(cols) > 1 else ""
                subject = cols[2].get_text(strip=True) if len(cols) > 2 else ""
                date_str = cols[3].get_text(strip=True) if len(cols) > 3 else ""

                # Find PDF link in the last column
                pdf_link = cols[-1].find("a")
                pdf_url = ""
                if pdf_link and pdf_link.get("href"):
                    href = pdf_link["href"]
                    pdf_url = href if href.startswith("http") else self.BASE_URL + href

                title = f"{notif_no} — {subject}" if notif_no else subject
                raw_text = self.fetch_pdf_text(pdf_url) if pdf_url else title
                time.sleep(2)

                results.append(RawUpdate(
                    title=title,
                    url=pdf_url or url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text or title,
                    scraped_at=datetime.utcnow(),
                    date_str=date_str,
                ))

            except Exception as e:
                print(f"[GST] Row parse error: {e}")
                continue

        return results
