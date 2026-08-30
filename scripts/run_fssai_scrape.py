"""
run_fssai_scrape.py — Run a full FSSAI scrape and persist it the same way
the /scrape/fssai API endpoint does, without needing the Flask server up.

Walks all pages via FSSAIScraper (see scrapers/fssai_scraper.py), runs the
PDF extraction cascade on every item, and writes one timestamped file to
data/ via api.storage.save_results — the same function the live API uses,
so output here is indistinguishable from an API-triggered scrape.

Full run (5 pages + PDF downloads + OCR fallback where needed) can take
well over an hour if the portal is rate-limiting — FSSAI has previously
gone quiet mid-run after repeated scrapes in a short window. If a run
stalls with no new page/item output for several minutes, it's more likely
throttling than a hang; stop and retry later rather than restarting
immediately into the same limit.

Usage (from the Normify/ project root):
    python scripts/run_fssai_scrape.py
"""

import sys
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from scrapers.fssai_scraper import FSSAIScraper
from api.routes import raw_update_to_dict
from api.storage import save_results


def main() -> None:
    print("[run] Starting full FSSAI scrape (all pages, full PDF extraction)...")
    updates = FSSAIScraper().scrape()
    print(f"[run] Scraper returned {len(updates)} raw items.")

    result_dicts = [raw_update_to_dict(u, quick=False) for u in updates]
    path = save_results("fssai", result_dicts, "full")
    print(f"[run] Saved to: {path}")


if __name__ == "__main__":
    main()
