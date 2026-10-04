"""
sebi_scraper.py — Scraper for SEBI Circulars (sebi.gov.in)

How it works:
  1. Hits the SEBI circulars page — static HTML with pagination.
  2. Parses a DataTables-style <table> where each row is one circular.
  3. Loops through pages by appending ?page=N to the URL.
  4. CAUTION (PARTIAL): Only scrapes the public /circulars section.
     Never touches filings, order details, or any login-required sections.
  Legal: SEBI circulars and regulations are public regulatory documents.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class SEBIScraper(BaseScraper):
    SOURCE_NAME = "SEBI"
    BASE_URL = "https://www.sebi.gov.in"
    CIRCULARS_URL = "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=1&ssid=3&smid=0"

    def scrape(self) -> list[RawUpdate]:
        all_results = []
        # Scrape first 3 pages
        for page_num in range(1, 4):
            print(f"[SEBI] Scraping page {page_num}")
            page_results = self._scrape_page(page_num)
            all_results.extend(page_results)
            if not page_results:
                break
            time.sleep(2)

        print(f"[SEBI] Total found: {len(all_results)}")
        return all_results

    def _scrape_page(self, page: int) -> list[RawUpdate]:
        url = f"{self.CIRCULARS_URL}&page={page}"
        resp = self.safe_get(url)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")

        # SEBI uses a DataTables-style table with class "dataTable"
        table = soup.find("table", {"class": lambda c: c and "dataTable" in c})
        if not table:
            # Fallback: find any styled table
            table = soup.find("table", class_="table")

        if not table:
            print(f"[SEBI] No table found on page {page}")
            return []

        tbody = table.find("tbody")
        rows = tbody.find_all("tr") if tbody else table.find_all("tr")[1:]
        results = []

        for row in rows:
            cols = row.find_all("td")
            if len(cols) < 2:
                continue

            try:
                # Typical SEBI table: Date | Circular Title (with PDF link)
                date_str = cols[0].get_text(strip=True)
                link_tag = row.find("a", href=True)

                if not link_tag:
                    continue

                title = link_tag.get_text(strip=True)
                href = link_tag["href"]
                full_url = href if href.startswith("http") else self.BASE_URL + href

                if not title or len(title) < 5:
                    continue

                raw_text = self.fetch_pdf_text(full_url) if full_url.lower().endswith(".pdf") else title
                time.sleep(2)

                results.append(RawUpdate(
                    title=title,
                    url=full_url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text or title,
                    scraped_at=datetime.utcnow(),
                    date_str=date_str,
                ))

            except Exception as e:
                print(f"[SEBI] Row error: {e}")
                continue

        return results
