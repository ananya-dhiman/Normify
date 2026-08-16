"""
income_tax_scraper.py — Scraper for Income Tax India What's New (incometaxindia.gov.in)

How it works:
  1. Hits the "What's New" page — static HTML.
  2. Finds the main content div (#whatsnew) and parses its table rows.
  3. Each row contains a date, description/title, and optionally a download link.
  4. Extracts PDF text if a download link is present.
  Legal: IT Act circulars and press releases are public domain under Copyright Act
         Section 52(1)(q) (government works).
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class IncomeTaxScraper(BaseScraper):
    SOURCE_NAME = "IncomeTax"
    BASE_URL = "https://www.incometaxindia.gov.in"
    WHATSNEW_URL = "https://www.incometaxindia.gov.in/pages/press-releases.aspx"

    def scrape(self) -> list[RawUpdate]:
        print(f"[IncomeTax] Scraping {self.WHATSNEW_URL}")
        resp = self.safe_get(self.WHATSNEW_URL)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        # The What's New section is a table inside a div with id "whatsnew"
        # Fallback: look for any table on the page if the ID changes
        container = soup.find(id="whatsnew") or soup.find("div", class_="press-release")
        table = container.find("table") if container else soup.find("table")

        if not table:
            # Last resort: grab all links from the page body
            print("[IncomeTax] No table found — trying link fallback")
            links = soup.select("div.content a[href]")
            for link in links[:20]:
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

        rows = table.find_all("tr")
        for row in rows[1:]:  # Skip header row
            cols = row.find_all("td")
            if not cols:
                continue

            try:
                # Typical structure: date | description | download link
                date_str = cols[0].get_text(strip=True) if len(cols) > 0 else ""
                title = cols[1].get_text(strip=True) if len(cols) > 1 else ""

                if not title or len(title) < 5:
                    continue

                # Look for any download link in the row
                link_tag = row.find("a", href=True)
                href = link_tag["href"] if link_tag else ""
                full_url = href if href.startswith("http") else self.BASE_URL + href if href else self.WHATSNEW_URL

                raw_text = self.fetch_pdf_text(full_url) if href.lower().endswith(".pdf") else title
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
                print(f"[IncomeTax] Row error: {e}")
                continue

        print(f"[IncomeTax] Found {len(results)} items")
        return results
