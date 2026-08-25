"""
api/storage.py — Persists scrape results to JSON files on disk.

Each call to /scrape/<source> or /scrape/all writes one timestamped file
under data/, using the same dict shape the API already returns
(raw_update_to_dict output). This is intentionally just JSON-on-disk —
swap for a database later if querying/dedup across runs becomes necessary.
"""

import json
import os
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def save_results(source: str, results: list[dict], mode: str) -> str:
    """
    Write scrape results to data/<source>_<timestamp>.json.
    Returns the path written to.
    """
    os.makedirs(DATA_DIR, exist_ok=True)

    timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
    filename = f"{source}_{timestamp}.json"
    path = os.path.join(DATA_DIR, filename)

    payload = {
        "source": source,
        "mode": mode,
        "scraped_at": datetime.utcnow().isoformat(),
        "count": len(results),
        "results": results,
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return path
