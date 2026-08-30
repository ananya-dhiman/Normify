"""
run_mca_scrape.py — Run MCA scraper and persist results to data/mca_<timestamp>.json.
"""

import sys
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from scrapers.mca_scraper import MCAScraper
from api.routes import raw_update_to_dict
from api.storage import save_results


def main() -> None:
    print("[run] Starting MCA scrape...")
    updates = MCAScraper().scrape()
    print(f"[run] MCAScraper returned {len(updates)} raw items.")

    result_dicts = [raw_update_to_dict(u, quick=False) for u in updates]
    path = save_results("mca", result_dicts, "full")
    print(f"[run] Saved to: {path}")


if __name__ == "__main__":
    main()
