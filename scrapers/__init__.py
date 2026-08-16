"""
scrapers/__init__.py — Scraper registry

Maps source name strings (used in API routes) to their scraper classes.
Add new scrapers here when they are created.
"""

from scrapers.mca_scraper import MCAScraper
from scrapers.gst_scraper import GSTScraper
from scrapers.cbic_scraper import CBICScraper
from scrapers.income_tax_scraper import IncomeTaxScraper
from scrapers.epf_scraper import EPFScraper
from scrapers.rbi_scraper import RBIScraper
from scrapers.sebi_scraper import SEBIScraper
from scrapers.fssai_scraper import FSSAIScraper
from scrapers.rss_scraper import RssScraper

# Registry: API route key -> scraper class
# Usage: SCRAPER_REGISTRY["mca"]().scrape()
SCRAPER_REGISTRY = {
    "mca":         MCAScraper,
    "gst":         GSTScraper,
    "cbic":        CBICScraper,
    "income_tax":  IncomeTaxScraper,
    "epf":         EPFScraper,
    "rbi":         RBIScraper,
    "sebi":        SEBIScraper,
    "fssai":       FSSAIScraper,
    "rss":         RssScraper,
}
