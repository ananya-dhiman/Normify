"""
corpus.py — Load and deduplicate scraped records from data/*.json.

Shared by check_extraction.py and the eventual weak-labeling script, so
there is exactly one definition of "is this a PDF link" and "is this the
same document" rather than each script guessing separately.

Two bugs this fixes that previously gave inflated/deflated counts:

1. PDF detection must not use a bare url.endswith(".pdf") — FSSAI links
   carry a rotating "?csrt=<token>" query string after the extension
   (…Notification.pdf?csrt=16664706785225497117), so a naive endswith
   check misses the majority of genuine PDF links.

2. Dedup must not key on the raw URL — that same csrt token changes
   between scrape runs, so the identical document gets a different URL
   each time it's re-scraped and looks like a new record.
"""

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).parent.parent))
from scrapers import relevance

DATA_DIR = Path(__file__).parent.parent / "data"

PDF_URL_RE = re.compile(r"\.pdf(\?|$)", re.IGNORECASE)


def is_pdf_url(url: str) -> bool:
    """True if the URL points at a .pdf, ignoring any query string after it."""
    return bool(url) and bool(PDF_URL_RE.search(url))


def normalize_url(url: str) -> str:
    """
    Strip the query string so a rotating token doesn't defeat dedup.
    Government file paths are static — the query string here is a
    CSRF-style token, never part of the document's identity.
    """
    if not url:
        return url
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def dedup_key(row: dict) -> str:
    """
    Identity for a scraped record. Title is the primary key — it's stable
    across repeat scrapes of the same live listing, whereas the URL is
    not: FSSAI's csrt token rotates per scrape, and a PDF link that failed
    to extract on one run falls back to a placeholder URL that a later,
    successful run won't share. Keying on title means both representations
    of the same document collide into one slot, where _better() picks the
    stronger extraction rather than letting them survive as two rows.
    """
    return f"title:{(row.get('title') or '').strip().lower()}"


def _better(a: dict, b: dict) -> dict:
    """Prefer the row with a real PDF link, then the one with more text."""
    a_pdf, b_pdf = is_pdf_url(a.get("url") or ""), is_pdf_url(b.get("url") or "")
    if a_pdf != b_pdf:
        return a if a_pdf else b
    a_words = len(str(a.get("raw_text") or "").split())
    b_words = len(str(b.get("raw_text") or "").split())
    return a if a_words >= b_words else b


def load_unique(source_filter: str = "") -> list[dict]:
    """
    Collect every data/*.json file, keep one row per document. When the
    same title appears more than once — across scrape runs, or within one
    if the site double-renders — keep whichever candidate is stronger per
    _better().
    """
    seen: dict[str, dict] = {}
    for path in sorted(DATA_DIR.glob("*.json")):
        if source_filter and not path.name.startswith(source_filter):
            continue
        with open(path, encoding="utf-8") as f:
            blob = json.load(f)
        if isinstance(blob, dict):
            if "results" in blob and isinstance(blob["results"], list):
                rows = blob["results"]
            elif "title" in blob and "raw_text" in blob:
                rows = [blob]
            else:
                continue
        elif isinstance(blob, list):
            rows = blob
        else:
            continue

        for row in rows:
            if not isinstance(row, dict):
                continue
            if "content_type" not in row:
                # Backfill for dumps saved before scrapers/relevance.py
                # existed — RawUpdate now sets this automatically on scrape.
                result = relevance.classify(row.get("title") or "")
                row["content_type"] = result.content_type
                row["is_noise"] = result.is_noise

            key = dedup_key(row)
            existing = seen.get(key)
            seen[key] = row if existing is None else _better(existing, row)
    return list(seen.values())


if __name__ == "__main__":
    import sys
    src = sys.argv[1] if len(sys.argv) > 1 else ""
    records = load_unique(src)
    pdf_count = sum(1 for r in records if is_pdf_url(r.get("url") or ""))
    print(f"unique documents : {len(records)}")
    print(f"with a PDF link  : {pdf_count}")
    print(f"without          : {len(records) - pdf_count}")
