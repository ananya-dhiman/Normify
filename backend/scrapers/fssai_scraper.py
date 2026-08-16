"""
fssai_scraper.py — Scraper for FSSAI Notifications (fssai.gov.in)

Scrapes all 6 official notification categories from static /cms/ pages:
  1. Notice for Comments    → /cms/notice-for-comments.php
  2. Draft Notifications    → /cms/draft-notification.php
  3. Gazette Notifications  → /cms/gazette-notification.php
  4. Ordinary Notifications → /cms/ordinary-notification.php
  5. WTO TBT Notifications  → /cms/wto-tbt-notification.php
  6. WTO SPS Notifications  → /cms/wto-sps-notification.php

Extraction strategy (all pages are static HTML — no Selenium required):
  - Parse ♦ bullet rows: title text + [Uploaded on : DD-MM-YYYY]
  - Find the adjacent PDF download link
  - Download and extract PDF text via BaseScraper.fetch_pdf_text()
  - Fallback: raw_text = title if PDF unavailable

Pagination:
  - Gazette page uses /notifications.php?pages=N (up to 19 pages)
  - Other pages are single-page lists
  - MAX_PAGES controls how many pages to fetch (default 2 ≈ 50 items)

Legal: FSSAI food safety standards are public regulatory documents.
"""

import re
import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


# How many paginated pages to fetch per source (each page ≈ 15-25 items).
# Set to None to fetch all available pages (slow — up to 19 pages for gazette).
MAX_PAGES = 2


class FSSAIScraper(BaseScraper):
    SOURCE_NAME = "FSSAI"
    BASE_URL = "https://www.fssai.gov.in"

    # All 6 official notification sources on the FSSAI portal.
    # Each maps a human-readable label → (cms_url, paginated_base_url_or_None)
    NOTIFICATION_SOURCES = {
        "Notice for Comments": (
            "https://www.fssai.gov.in/cms/notice-for-comments.php",
            "https://www.fssai.gov.in/notifications.php?notification=notice-for-comments&pages={page}",
        ),
        "Draft Notifications": (
            "https://www.fssai.gov.in/cms/draft-notification.php",
            "https://www.fssai.gov.in/notifications.php?notification=draft-notification&pages={page}",
        ),
        "Gazette Notifications": (
            "https://www.fssai.gov.in/cms/gazette-notification.php",
            "https://www.fssai.gov.in/notifications.php?pages={page}",
        ),
        "Ordinary Notifications": (
            "https://www.fssai.gov.in/cms/ordinary-notification.php",
            "https://www.fssai.gov.in/notifications.php?notification=ordinary-notification&pages={page}",
        ),
        "WTO TBT Notifications": (
            "https://www.fssai.gov.in/cms/wto-tbt-notification.php",
            None,  # single-page listing
        ),
        "WTO SPS Notifications": (
            "https://www.fssai.gov.in/cms/wto-sps-notification.php",
            None,  # single-page listing
        ),
    }

    def scrape(self) -> list[RawUpdate]:
        """
        Scrape all 6 FSSAI notification categories and return combined results.
        """
        all_results: list[RawUpdate] = []

        for label, (cms_url, paginated_url_template) in self.NOTIFICATION_SOURCES.items():
            print(f"[FSSAI] Scraping '{label}'...")
            try:
                items = self._scrape_source(label, cms_url, paginated_url_template)
                all_results.extend(items)
                print(f"[FSSAI] '{label}': {len(items)} items found.")
            except Exception as e:
                print(f"[FSSAI] Error scraping '{label}': {e}")
            time.sleep(2)  # polite delay between sources

        print(f"[FSSAI] Total items scraped: {len(all_results)}")
        return all_results

    # ------------------------------------------------------------------
    # Internal scraping helpers
    # ------------------------------------------------------------------

    def _scrape_source(
        self,
        label: str,
        cms_url: str,
        paginated_url_template: str | None,
    ) -> list[RawUpdate]:
        """
        Fetch and parse a notification listing page.
        If paginated_url_template is provided, also fetches pages 2..MAX_PAGES.
        """
        results: list[RawUpdate] = []

        # Always fetch the primary /cms/ URL (page 1)
        resp = self.safe_get(cms_url)
        if resp:
            items = self._parse_notification_page(resp.text, label)
            results.extend(items)

        # Fetch additional paginated pages if available
        if paginated_url_template and MAX_PAGES and MAX_PAGES > 1:
            for page_num in range(2, MAX_PAGES + 1):
                paginated_url = paginated_url_template.format(page=page_num)
                time.sleep(1)
                resp = self.safe_get(paginated_url)
                if resp:
                    items = self._parse_notification_page(resp.text, label)
                    if not items:
                        break  # no more content on this page
                    results.extend(items)

        # Enrich results with PDF text (sequential with polite delay)
        enriched: list[RawUpdate] = []
        for item in results:
            enriched.append(self._enrich_with_pdf(item))
            time.sleep(0.5)

        return enriched

    def _parse_notification_page(self, html: str, label: str) -> list[RawUpdate]:
        """
        Parse a FSSAI notification listing page and extract RawUpdate items.

        The FSSAI page structure for notification entries looks like:

            April  2026
            ♦ Title of the notification  [Uploaded on : 13-04-2026]
              <a href="/upload/notifications/.../file.pdf">Download [0.73 MB]</a>

        We identify entries by the ♦ diamond bullet (U+2666) in text nodes,
        then extract the title, date, and adjacent PDF download link.
        """
        soup = BeautifulSoup(html, "html.parser")
        results: list[RawUpdate] = []

        # Date pattern: [Uploaded on : DD-MM-YYYY]
        date_re = re.compile(
            r"\[Uploaded\s+on\s*:\s*(\d{2}-\d{2}-\d{4})\]", re.IGNORECASE
        )

        # Strategy 1: walk all text nodes containing '♦'
        # Each such node contains the title + upload date
        seen_urls: set[str] = set()

        for element in soup.find_all(string=re.compile(r"♦|&#9830;")):
            raw = element.strip()
            if not raw:
                continue

            # Clean up the title: remove ♦, the date tag, and excess whitespace
            date_match = date_re.search(raw)
            date_str = date_match.group(1) if date_match else ""

            title = date_re.sub("", raw)
            title = title.replace("♦", "").strip()
            title = re.sub(r"\s+", " ", title)

            if not title or len(title) < 6:
                continue

            # Find the nearest <a href="...pdf"> link — look in parent and siblings
            pdf_url = self._find_pdf_link_near(element)

            if pdf_url and pdf_url in seen_urls:
                continue  # skip duplicates (pages often render the same link twice)

            if pdf_url:
                seen_urls.add(pdf_url)

            results.append(
                RawUpdate(
                    title=title[:300],
                    url=pdf_url or self.BASE_URL,
                    source=f"{self.SOURCE_NAME}_{label.replace(' ', '_')}",
                    raw_text=title,   # will be replaced by PDF text in _enrich_with_pdf
                    scraped_at=datetime.utcnow(),
                    date_str=date_str,
                )
            )

        # Strategy 2: fallback — find all PDF links with a meaningful title
        # (covers pages where ♦ bullets are rendered differently)
        if not results:
            results = self._fallback_parse_pdf_links(soup, label, seen_urls)

        return results

    def _find_pdf_link_near(self, element) -> str | None:
        """
        Given a BeautifulSoup NavigableString, find the nearest PDF download link.

        FSSAI gazette DOM structure (confirmed):
            <p>
              <strong>♦ Gazette Notification... [Uploaded on : DD-MM-YYYY]</strong>
            </p>
            <ul>
              <li><a href="/upload/notifications/.../file.pdf">Download [X MB]</a></li>
            </ul>

        So the PDF link is in a sibling of the *grandparent* (<strong>'s parent is <p>,
        <p>'s sibling is <ul>). We walk up ancestor levels and check siblings at each.
        Returns the absolute PDF URL or None.
        """
        # Build a list of ancestors to try: parent, grandparent, great-grandparent
        ancestors = []
        node = element.parent
        for _ in range(4):
            if node is None:
                break
            ancestors.append(node)
            node = node.parent

        for ancestor in ancestors:
            # Check within the ancestor itself
            pdf_link = ancestor.find("a", href=re.compile(r"\.pdf", re.IGNORECASE))
            if pdf_link and pdf_link.get("href"):
                return self._abs_url(pdf_link["href"])

            # Check next siblings of the ancestor (up to 5)
            sibling = ancestor.find_next_sibling()
            for _ in range(5):
                if sibling is None:
                    break
                if hasattr(sibling, "find"):
                    pdf_link = sibling.find("a", href=re.compile(r"\.pdf", re.IGNORECASE))
                    if pdf_link and pdf_link.get("href"):
                        return self._abs_url(pdf_link["href"])
                    # sibling itself might be the <a>
                    if getattr(sibling, "name", None) == "a":
                        href = sibling.get("href", "")
                        if re.search(r"\.pdf", href, re.IGNORECASE):
                            return self._abs_url(href)
                sibling = sibling.find_next_sibling()

        return None

    def _fallback_parse_pdf_links(
        self, soup: BeautifulSoup, label: str, seen_urls: set
    ) -> list[RawUpdate]:
        """
        Last-resort parser: collect all PDF anchor tags with a meaningful title.
        Used when the ♦ bullet strategy finds nothing (page structure changed).
        """
        results = []
        date_re = re.compile(
            r"\[Uploaded\s+on\s*:\s*(\d{2}-\d{2}-\d{4})\]", re.IGNORECASE
        )

        for link in soup.find_all("a", href=re.compile(r"\.pdf", re.IGNORECASE)):
            href = link.get("href", "")
            if not href:
                continue

            pdf_url = self._abs_url(href)
            if pdf_url in seen_urls:
                continue
            seen_urls.add(pdf_url)

            # Try to find the title in the surrounding context
            title = ""
            date_str = ""

            # Walk up the DOM looking for sibling text with a ♦ bullet or date
            for ancestor in [link.parent, getattr(link.parent, "parent", None)]:
                if ancestor is None:
                    continue
                ancestor_text = ancestor.get_text(separator=" ", strip=True)
                date_match = date_re.search(ancestor_text)
                if date_match:
                    date_str = date_match.group(1)
                raw_title = date_re.sub("", ancestor_text)
                raw_title = raw_title.replace("♦", "").replace("Download", "").strip()
                raw_title = re.sub(r"\s+", " ", raw_title)
                if len(raw_title) > 10:
                    title = raw_title[:300]
                    break

            if not title:
                # Use the filename as a last resort
                title = href.split("/")[-1].replace("%20", " ").replace(".pdf", "")

            if len(title) < 6:
                continue

            results.append(
                RawUpdate(
                    title=title,
                    url=pdf_url,
                    source=f"{self.SOURCE_NAME}_{label.replace(' ', '_')}",
                    raw_text=title,
                    scraped_at=datetime.utcnow(),
                    date_str=date_str,
                )
            )

        return results

    def _enrich_with_pdf(self, update: RawUpdate) -> RawUpdate:
        """
        If the item's URL points to a PDF, download it and extract text.
        Sets raw_text to the extracted content; falls back to the title on failure.
        """
        if update.url and update.url.lower().endswith(".pdf"):
            pdf_text = self.fetch_pdf_text(update.url)
            if pdf_text and len(pdf_text) > 20:
                update.raw_text = pdf_text
        return update

    def _abs_url(self, href: str) -> str:
        """Resolve a relative href to an absolute FSSAI URL."""
        if href.startswith("http://") or href.startswith("https://"):
            return href
        if href.startswith("/"):
            return self.BASE_URL + href
        return self.BASE_URL + "/" + href

    # ------------------------------------------------------------------
    # Selenium fallback (kept for resilience — not normally needed since
    # all FSSAI notification pages are static HTML)
    # ------------------------------------------------------------------

    def _try_selenium_fallback(self, url: str, label: str = "") -> list[RawUpdate]:
        """
        Use headless Chrome as a fallback for JS-rendered pages.
        All current FSSAI notification pages are static, so this is rarely called.
        """
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.chrome.service import Service
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            from webdriver_manager.chrome import ChromeDriverManager
        except ImportError:
            print("[FSSAI] Selenium not installed — skipping Selenium fallback")
            return []

        driver = None
        results: list[RawUpdate] = []

        try:
            opts = Options()
            opts.add_argument("--headless")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-dev-shm-usage")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--window-size=1920,1080")
            opts.add_argument(f"user-agent={self.HEADERS['User-Agent']}")

            driver = webdriver.Chrome(
                service=Service(ChromeDriverManager().install()),
                options=opts,
            )
            driver.set_page_load_timeout(30)
            driver.get(url)

            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "a"))
            )
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(2)

            items = self._parse_notification_page(driver.page_source, label)
            results.extend(items)

        except Exception as e:
            print(f"[FSSAI] Selenium error at {url}: {e}")

        finally:
            if driver:
                driver.quit()

        return results