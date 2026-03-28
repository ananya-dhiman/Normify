"""
Example scraper stub for MCA (Ministry of Corporate Affairs).
Copy this file and rename for each new portal.
"""
from scrapers.base_scraper import BaseScraper, RawPolicy


class MCAScraper(BaseScraper):
    BASE_URL = "https://www.mca.gov.in/content/mca/global/en/acts-rules/notifications.html"

    def scrape(self) -> list[RawPolicy]:
        # TODO: implement actual HTTP + BeautifulSoup / Playwright scraping
        return []
