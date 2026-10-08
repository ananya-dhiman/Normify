"""
scrapers/__init__.py — the active scraper registry.

Scope was narrowed to the FMCG food startup vertical per the Activity 7
review: shallow coverage of many unrelated portals was replaced with an
end-to-end pipeline across the three regulators that actually govern a food
business.

  MCA    corporate existence and annual filings
  CBIC   indirect tax, HSN classification, returns
  GST    the GST portal, same regulator as CBIC for our purposes
  FSSAI  licensing, labelling, food safety standards

The five scrapers for EPFO, RBI, SEBI, Income Tax and the RSS aggregator are
kept under scrapers/archive/. They still work; they are simply not part of
the vertical, so they are not registered and not ingested. See
archive/README.md before bringing one back.

Registration is deliberately fault-tolerant. Scrapers for JavaScript-heavy
portals import Selenium at module load, so a plain `from scrapers import
SCRAPER_REGISTRY` used to raise ModuleNotFoundError on a machine without it
and take down the whole API and the ingestion CLI, including commands that
never touch a scraper. A scraper whose dependencies are missing is now
skipped and recorded in UNAVAILABLE_SCRAPERS, so the rest of the system runs
and the reason is visible rather than fatal.
"""
from importlib import import_module

# Route key -> (module, class name)
_SCRAPER_SPECS = {
    "mca":   ("scrapers.mca_scraper", "MCAScraper"),
    "gst":   ("scrapers.gst_scraper", "GSTScraper"),
    "cbic":  ("scrapers.cbic_scraper", "CBICScraper"),
    "fssai": ("scrapers.fssai_scraper", "FSSAIScraper"),
}

SCRAPER_REGISTRY = {}
UNAVAILABLE_SCRAPERS = {}

for _key, (_module_path, _class_name) in _SCRAPER_SPECS.items():
    try:
        SCRAPER_REGISTRY[_key] = getattr(import_module(_module_path), _class_name)
    except Exception as _exc:  # ImportError, or a missing driver at import time
        UNAVAILABLE_SCRAPERS[_key] = f"{type(_exc).__name__}: {_exc}"


def registry_status() -> dict:
    """What is loadable right now, for /health and the ingestion CLI."""
    return {
        "available": sorted(SCRAPER_REGISTRY),
        "unavailable": UNAVAILABLE_SCRAPERS,
    }


__all__ = ["SCRAPER_REGISTRY", "UNAVAILABLE_SCRAPERS", "registry_status"]
