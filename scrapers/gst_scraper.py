"""
gst_scraper.py — Scraper for GST Portal advisories, releases, and notifications.

Targets:
  - https://services.gst.gov.in/services/advisory/advisoryandreleases (GST Portal)
  - CBIC GST Circulars / Advisories fallback

Extraction flow:
  1. Headless browser rendering via BaseScraper.get_webdriver().
  2. Parses advisory cards (title, date, categories, brief summary).
  3. Detects embedded PDF circular links and enriches with pdf_extract cascade.
"""

import re
import time
from datetime import datetime, timezone
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class GSTScraper(BaseScraper):
    SOURCE_NAME = "GST"
    ADVISORY_URL = "https://services.gst.gov.in/services/advisory/advisoryandreleases"
    CBIC_GST_URL = "https://www.cbic.gov.in/entities/cbic-content-gst/circulars"

    def scrape(self) -> list[RawUpdate]:
        print("[GST] Starting GST Portal advisory scrape...")
        results: list[RawUpdate] = []
        driver = None

        try:
            driver = self.get_webdriver()
            driver.set_page_load_timeout(35)

            print(f"[GST] Navigating to {self.ADVISORY_URL}")
            driver.get(self.ADVISORY_URL)

            print("[GST] Waiting for JS rendering...")
            time.sleep(12)

            soup = BeautifulSoup(driver.page_source, "html.parser")
            items = self._parse_advisories(soup)
            print(f"[GST] Found {len(items)} advisories on portal.")

            for item in items:
                enriched = self._enrich_advisory(item)
                results.append(enriched)
                time.sleep(0.5)

        except Exception as e:
            print(f"[GST] Portal scrape encountered an error: {e}")
            # Fallback to direct HTTP CBIC / GST notices if portal is unreachable
            results.extend(self._fallback_scrape_cbic())
        finally:
            if driver:
                driver.quit()

        print(f"[GST] Successfully extracted {len(results)} items.")
        return results

    def _parse_advisories(self, soup: BeautifulSoup) -> list[RawUpdate]:
        results = []
        news_items = soup.find_all(["li", "div"], class_=re.compile(r"news-item|advisory", re.IGNORECASE))
        if not news_items:
            news_items = soup.find_all("li", class_="news-item-dtl")

        for item in news_items:
            try:
                title_tag = item.find(["h3", "h4", "a", "strong"], class_=re.compile(r"header|title|heading", re.IGNORECASE))
                if not title_tag:
                    title_tag = item.find("h3") or item.find("a")
                
                title = title_tag.get("title", title_tag.get_text(strip=True)) if title_tag else ""
                title = re.sub(r"\s+", " ", title).strip()

                if not title or len(title) < 5:
                    continue

                date_tag = item.find(["p", "span"], class_=re.compile(r"date|time", re.IGNORECASE))
                date_str = date_tag.get_text(strip=True) if date_tag else ""

                text_tag = item.find(["p", "div"], class_=re.compile(r"brieftext|desc|body", re.IGNORECASE))
                raw_text = text_tag.get_text(separator="\n", strip=True) if text_tag else title

                # Find any PDF links
                pdf_link = item.find("a", href=re.compile(r"\.pdf", re.IGNORECASE))
                url = self.ADVISORY_URL
                if pdf_link and pdf_link.get("href"):
                    href = pdf_link["href"]
                    url = href if href.startswith("http") else f"https://services.gst.gov.in{href}"
                else:
                    links_in_text = re.findall(r"https?://[^\s]+\.pdf", raw_text)
                    if links_in_text:
                        url = links_in_text[0]

                results.append(RawUpdate(
                    title=title,
                    url=url,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text,
                    scraped_at=datetime.now(timezone.utc),
                    date_str=date_str,
                ))
            except Exception as row_err:
                print(f"[GST] Error parsing item: {row_err}")
                continue

        return results

    def _enrich_advisory(self, item: RawUpdate) -> RawUpdate:
        if item.url and item.url.endswith(".pdf"):
            res = self.fetch_pdf(item.url)
            item.extraction_method = res.method
            item.extraction_quality = res.quality
            item.extraction_words = res.word_count
            if res.text:
                item.raw_text = res.text
        else:
            # Embedded text
            from scrapers import pdf_extract
            quality, words, _ = pdf_extract.score(item.raw_text)
            item.extraction_method = "html-embedded"
            item.extraction_quality = quality
            item.extraction_words = words
        return item

    def _fallback_scrape_cbic(self) -> list[RawUpdate]:
        """Fallback lightweight HTTP fetch for CBIC GST updates."""
        print("[GST] Trying fallback CBIC notifications...")
        resp = self.safe_get("https://taxinformation.cbic.gov.in/content-page/gst-circulars")
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        items = []
        for a in soup.find_all("a", href=re.compile(r"\.pdf", re.IGNORECASE))[:10]:
            title = a.get_text(strip=True)
            if len(title) > 6:
                items.append(RawUpdate(
                    title=f"GST Circular: {title}",
                    url=a["href"] if a["href"].startswith("http") else f"https://taxinformation.cbic.gov.in{a['href']}",
                    source=self.SOURCE_NAME,
                    raw_text=title,
                    scraped_at=datetime.now(timezone.utc),
                    date_str="2025-2026",
                ))
        return items
