"""
gst_scraper.py — Scraper for GST Portal advisories (services.gst.gov.in)

HOW IT WORKS:
  1. The GST advisories page is a Single Page Application (SPA).
  2. We use Selenium in headless mode to render the JavaScript content.
  3. We wait for the 'news-item' elements to appear.
  4. We extract the Title, Date, Category tags, and the full advisory text.

ENVIRONMENT:
  - Requires Selenium and a working ChromeDriver.
  - The driver path is specifically set to the working version on this machine.
"""

import time
import re
from datetime import datetime
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

from scrapers.base_scraper import BaseScraper, RawUpdate

class GSTScraper(BaseScraper):
    SOURCE_NAME = "GST"
    # This is the new URL for advisories and releases
    ADVISORY_URL = "https://services.gst.gov.in/services/advisory/advisoryandreleases"
    # Working driver path discovered during environment fix
    DRIVER_PATH = r'C:\Users\Admin\.wdm\drivers\chromedriver\win64\147.0.7727.117\chromedriver-win32\chromedriver.exe'

    def scrape(self) -> list[RawUpdate]:
        print(f"[GST] Logic: Selenium Headless Rendering")
        results = []    
        driver = None
        
        try:
            # 1. Setup Headless Chrome
            opts = Options()
            opts.add_argument('--headless')
            opts.add_argument('--no-sandbox')
            opts.add_argument('--disable-gpu')
            opts.add_argument('--window-size=1920,1080')
            # Use a realistic User-Agent to avoid generic blocks
            opts.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

            service = Service(self.DRIVER_PATH)
            driver = webdriver.Chrome(service=service, options=opts)
            driver.set_page_load_timeout(30)
            
            print(f"[GST] Navigating to {self.ADVISORY_URL}")
            driver.get(self.ADVISORY_URL)
            
            # 2. Wait for JS to render the list (max 20 seconds)
            print("[GST] Waiting for content to render...")
            time.sleep(15) 
            
            # 3. Capture the rendered HTML
            html = driver.page_source
            soup = BeautifulSoup(html, 'html.parser')
            
            # 4. Parse the Blueprint structure
            # Items are in <li class="news-item-dtl">
            news_items = soup.find_all('li', class_='news-item-dtl')
            print(f"[GST] Found {len(news_items)} advisories on page.")
            
            for item in news_items:
                try:
                    # Title is in <h3 class="news-item--header">
                    title_tag = item.find('h3', class_='news-item--header')
                    # Use the 'title' attribute if available for complete title
                    title = title_tag.get('title', title_tag.get_text(strip=True)) if title_tag else "Untitled Advisory"
                    
                    # Date is in <p class="news-item--date">
                    date_tag = item.find('p', class_='news-item--date')
                    date_str = date_tag.get_text(strip=True) if date_tag else ""
                    
                    # Full text is in the <p class="news-item--brieftext">
                    text_tag = item.find('p', class_='news-item--brieftext')
                    raw_text = text_tag.get_text(separator='\n', strip=True) if text_tag else ""
                    
                    # Check for links in the text
                    # Often the PDF links are listed directly in the text body
                    url = self.ADVISORY_URL
                    links_in_text = re.findall(r'https?://[^\s]+\.pdf', raw_text)
                    if links_in_text:
                        url = links_in_text[0] # Take the first PDF link found

                    # Create Update entry
                    results.append(RawUpdate(
                        title=title,
                        url=url,
                        source=self.SOURCE_NAME,
                        raw_text=raw_text,
                        scraped_at=datetime.utcnow(),
                        date_str=date_str
                    ))
                except Exception as row_err:
                    print(f"[GST] Error parsing a row: {row_err}")
                    continue

        except Exception as e:
            print(f"[GST] Scraper failed: {e}")
        finally:
            if driver:
                driver.quit()

        print(f"[GST] Successfully extracted {len(results)} items.")
        return results
