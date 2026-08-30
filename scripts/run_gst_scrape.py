"""
run_gst_scrape.py — Run GST scraper and persist results to data/gst_<timestamp>.json.
"""

import sys
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from scrapers.gst_scraper import GSTScraper
from api.routes import raw_update_to_dict
from api.storage import save_results


def main() -> None:
    print("[run] Starting GST advisory scrape...")
    updates = GSTScraper().scrape()
    print(f"[run] GSTScraper returned {len(updates)} raw items.")

    result_dicts = [raw_update_to_dict(u, quick=False) for u in updates]
    path = save_results("gst", result_dicts, "full")
    print(f"[run] Saved to: {path}")


if __name__ == "__main__":
    main()
