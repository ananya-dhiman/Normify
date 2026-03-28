"""
fssai_scraper.py — Scraper for FSSAI Notifications (fssai.gov.in)

How it works:
  FSSAI's notifications page is JavaScript-rendered (content loaded via AJAX).
  Strategy A (preferred): Try to intercept the internal XHR/API call that the page
    makes to load notification data — much faster than running a full browser.
  Strategy B (fallback): Use Selenium headless Chrome to fully render the page,
    then hand the rendered HTML to BeautifulSoup for parsing.
  Strategy C (graceful degradation): If Selenium is not installed or ChromeDriver
    is unavailable, log a warning and return an empty list rather than crashing.
  Legal: FSSAI food safety standards are public regulatory documents.
"""

import time
from datetime import datetime
from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


class FSSAIScraper(BaseScraper):
    SOURCE_NAME = "FSSAI"
    BASE_URL = "https://www.fssai.gov.in"
    NOTIF_URL = "https://www.fssai.gov.in/cms/notifications.php"
    # Internal API endpoint found via DevTools Network → Fetch/XHR tab
    API_URL = "https://www.fssai.gov.in/api/notifications/list"

    def scrape(self) -> list[RawUpdate]:
        # Strategy A: Try the internal XHR API first (no browser needed)
        results = self._try_xhr_api()
        if results:
            print(f"[FSSAI] XHR API succeeded: {len(results)} items")
            return results

        # Strategy B: Fall back to Selenium full-browser rendering
        print("[FSSAI] XHR API failed — trying Selenium")
        return self._try_selenium()

    def _try_xhr_api(self) -> list[RawUpdate]:
        """
        Attempt to call the internal API that FSSAI's JavaScript uses to load
        notifications. Found by inspecting the Network → Fetch/XHR tab in DevTools.
        Returns empty list if the API is unreachable or returns unexpected data.
        """
        headers = {
            **self.HEADERS,
            "Accept": "application/json, text/plain, */*",
            "Referer": self.NOTIF_URL,
            "X-Requested-With": "XMLHttpRequest",
        }
        params = {"page": 1, "per_page": 20, "type": "notification"}

        try:
            import requests
            resp = requests.get(self.API_URL, headers=headers, params=params, timeout=15)
            if resp.status_code != 200:
                return []

            data = resp.json()
            items = data.get("data", data.get("notifications", []))

            results = []
            for item in items:
                title = item.get("title", item.get("notification_title", ""))
                url = item.get("url", item.get("file_url", self.NOTIF_URL))
                date_str = item.get("date", item.get("published_date", ""))

                if not title:
                    continue

                full_url = url if url.startswith("http") else self.BASE_URL + url
                results.append(RawUpdate(
                    title=title,
                    url=full_url,
                    source=self.SOURCE_NAME,
                    raw_text=title,
                    scraped_at=datetime.utcnow(),
                    date_str=str(date_str),
                ))
            return results

        except Exception as e:
            print(f"[FSSAI] XHR API error: {e}")
            return []

    def _try_selenium(self) -> list[RawUpdate]:
        """
        Run headless Chrome via Selenium to fully render the JS-heavy page,
        then parse the rendered HTML with BeautifulSoup.
        Returns empty list + logs warning if Selenium is not installed.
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
            print("[FSSAI] Selenium not installed — skipping. Run: pip install selenium webdriver-manager")
            return []

        driver = None
        results = []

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
            driver.get(self.NOTIF_URL)

            # Explicit wait: pause until the notification list container appears
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.notification-list, table, ul.list"))
            )

            # Scroll to trigger any lazy-loading
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(1)

            # Hand fully-rendered HTML to BeautifulSoup
            soup = BeautifulSoup(driver.page_source, "html.parser")

            for link in soup.select("div.notification-list a, table tbody tr td a, ul li a")[:30]:
                title = link.get_text(strip=True)
                href = link.get("href", "")
                if not title or len(title) < 5:
                    continue
                full_url = href if href.startswith("http") else self.BASE_URL + href
                results.append(RawUpdate(
                    title=title,
                    url=full_url,
                    source=self.SOURCE_NAME,
                    raw_text=title,
                    scraped_at=datetime.utcnow(),
                ))
                time.sleep(2)

        except Exception as e:
            print(f"[FSSAI] Selenium error: {e}")

        finally:
            if driver:
                driver.quit()  # Always close the browser to free memory

        print(f"[FSSAI] Selenium found {len(results)} items")
        return results
