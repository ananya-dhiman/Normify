"""
rbi_scraper.py — Scraper for RBI Notifications (rbi.org.in)

How it works:
  1. Hits the RBI notifications listing page — static HTML.
  2. Parses list items where each item has a date <span> and an anchor with the title.
  3. Resolves relative PDF/HTML links to absolute URLs.
  4. CAUTION: RBI has a ToS page — this scraper only hits the public notifications
     listing page, never dynamic sections requiring authentication.
  Legal: RBI master circulars and press releases are public documents.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class RBIScraper(BaseScraper):
    SOURCE_NAME = "RBI"
    BASE_URL = "https://www.rbi.org.in"
    NOTIF_URL = "https://www.rbi.org.in/Scripts/NotificationUser.aspx"

    def scrape(self) -> list[RawUpdate]:
        print(f"[RBI] Scraping {self.NOTIF_URL}")
        resp = self.safe_get(self.NOTIF_URL)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        # RBI notifications use an unordered list with class "notifications"
        # Each <li> has: a <span> for date and an <a> for the notification title
        items = soup.select("ul.notifications li")

        # Fallback: try table rows if the layout has a tabular format
        if not items:
            items = soup.select("table tbody tr")

        if not items:
            print("[RBI] No notification items found — page structure may differ")
            # Generic fallback: grab all links from content area
            content = soup.find("div", id="primary") or soup.find("div", class_="content")
            if content:
                for link in content.find_all("a", href=True)[:20]:
                    title = link.get_text(strip=True)
                    if len(title) < 5:
                        continue
                    href = link["href"]
                    full_url = href if href.startswith("http") else self.BASE_URL + href
                    results.append(RawUpdate(
                        title=title, url=full_url, source=self.SOURCE_NAME,
                        raw_text=title, scraped_at=datetime.utcnow(),
                    ))
            return results

        for item in items[:30]:
            try:
                # Date is in a <span> sibling; title is in the <a> tag
                date_tag = item.find("span")
                date_str = date_tag.get_text(strip=True) if date_tag else ""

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
                    date_str=date_str,
                ))

            except Exception as e:
                print(f"[RBI] Item error: {e}")
                continue

        print(f"[RBI] Found {len(results)} items")
        return results
