"""
run_fssai_food_law.py — Scrapes FSSAI Statutory Food Law (Act 2006 & Regulations).

Targets:
  - https://fssai.gov.in/food-law/act-2006
  - https://fssai.gov.in/food-law/regulations

Extracts:
  - Food Safety and Standards Act 2006 (Compendium & principal Act)
  - All principal regulations (Licensing, Product Standards, Food Additives,
    Packaging, Labelling & Display, Contaminants/Toxins, Organic Food, etc.)
  - Corrigenda, Amendments, and Directions

Downloads PDFs and enriches each record using the pdf_extract cascade.
Persists output via api.storage.save_results.
"""

import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scrapers.base_scraper import BaseScraper, RawUpdate
from scrapers import relevance
from api.routes import raw_update_to_dict
from api.storage import save_results

BASE_URL = "https://fssai.gov.in"
ACT_2006_URL = "https://fssai.gov.in/food-law/act-2006"
REGULATIONS_URL = "https://fssai.gov.in/food-law/regulations"


class FSSAIFoodLawScraper(BaseScraper):
    SOURCE_NAME = "FSSAI_FOOD_LAW"

    def scrape(self) -> list[RawUpdate]:
        print("[FSSAI Food Law] Starting statutory scrape for Act 2006 & Regulations...")
        results: list[RawUpdate] = []
        driver = None

        try:
            driver = self.get_webdriver()
            driver.set_page_load_timeout(30)

            # 1. Scrape Act 2006
            print(f"[FSSAI Food Law] Fetching {ACT_2006_URL}...")
            driver.get(ACT_2006_URL)
            time.sleep(6)
            act_soup = BeautifulSoup(driver.page_source, "html.parser")
            act_items = self._parse_act_page(act_soup)
            print(f"[FSSAI Food Law] Found {len(act_items)} items on Act 2006 page.")
            results.extend(act_items)

            # 2. Scrape Regulations
            print(f"[FSSAI Food Law] Fetching {REGULATIONS_URL}...")
            driver.get(REGULATIONS_URL)
            time.sleep(8)
            reg_soup = BeautifulSoup(driver.page_source, "html.parser")
            reg_items = self._parse_regulations_page(reg_soup)
            print(f"[FSSAI Food Law] Found {len(reg_items)} items on Regulations page.")
            results.extend(reg_items)

        except Exception as e:
            print(f"[FSSAI Food Law] Scraper error: {e}")
        finally:
            if driver:
                driver.quit()

        # Enrich with PDF text
        print(f"[FSSAI Food Law] Downloading & extracting text for {len(results)} statutory items...")
        enriched: list[RawUpdate] = []
        for i, item in enumerate(results, 1):
            print(f"  [{i:>2}/{len(results)}] Extracting: {item.title[:60]}...")
            enriched_item = self._enrich_item(item)
            enriched.append(enriched_item)
            time.sleep(0.5)

        return enriched

    def _parse_act_page(self, soup: BeautifulSoup) -> list[RawUpdate]:
        items = []
        seen = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if ".pdf" not in href.lower():
                continue
            abs_url = urljoin(BASE_URL, href)
            if abs_url in seen:
                continue
            seen.add(abs_url)

            raw_title = a.get_text(strip=True)
            parent_text = a.parent.get_text(strip=True) if a.parent else ""
            title = parent_text if len(parent_text) > len(raw_title) else raw_title
            title = re.sub(r"\s+", " ", title).strip()

            if not title or len(title) < 4:
                title = href.split("/")[-1].replace(".pdf", "").replace("_", " ")

            title = f"FSSAI Act 2006 - {title}"

            items.append(RawUpdate(
                title=title[:300],
                url=abs_url,
                source=self.SOURCE_NAME,
                raw_text=title,
                scraped_at=datetime.now(timezone.utc),
                date_str="2006",
            ))
        return items

    def _parse_regulations_page(self, soup: BeautifulSoup) -> list[RawUpdate]:
        items = []
        seen = set()
        
        # Look for cards / table sections
        for section in soup.find_all(["div", "tr", "li"]):
            links = section.find_all("a", href=re.compile(r"\.pdf", re.IGNORECASE))
            if not links:
                continue
            
            section_title = section.find(["h2", "h3", "h4", "h5", "strong", "span"])
            prefix = section_title.get_text(strip=True) if section_title else "Regulation"
            
            for a in links:
                href = a.get("href", "")
                abs_url = urljoin(BASE_URL, href)
                if abs_url in seen:
                    continue
                seen.add(abs_url)

                link_text = a.get_text(strip=True)
                title = f"{prefix}: {link_text}" if prefix and prefix not in link_text else link_text
                title = re.sub(r"\s+", " ", title).strip()
                if len(title) < 5:
                    title = href.split("/")[-1].replace(".pdf", "").replace("_", " ")
                
                title = f"FSSAI Regulation - {title}"

                items.append(RawUpdate(
                    title=title[:300],
                    url=abs_url,
                    source=self.SOURCE_NAME,
                    raw_text=title,
                    scraped_at=datetime.now(timezone.utc),
                    date_str="2011-2026",
                ))
        return items

    def _enrich_item(self, update: RawUpdate) -> RawUpdate:
        result = self.fetch_pdf(update.url)
        update.extraction_method = result.method
        update.extraction_quality = result.quality
        update.extraction_words = result.word_count
        if result.text:
            update.raw_text = result.text
        return update


def main() -> None:
    print("=" * 72)
    print("  Normify — FSSAI Statutory Law Scraping (Act 2006 & Regulations)")
    print("=" * 72)

    scraper = FSSAIFoodLawScraper()
    updates = scraper.scrape()
    print(f"[run] Extracted {len(updates)} statutory documents.")

    result_dicts = [raw_update_to_dict(u, quick=False) for u in updates]
    path = save_results("fssai_food_law", result_dicts, "statutory")
    print(f"[run] Saved to: {path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
