"""
build_corpus.py — Persist the tiered extraction cascade's output once.

check_extraction.py answers "how good is our corpus" but is read-only —
every PDF it downloads and OCRs gets thrown away after the report. This
script runs the same cascade (via corpus.load_unique() + fetch_pdf(), so
there is exactly one dedup/extraction path, not two) and writes the
result to data/corpus.json: one row per unique document, with whatever
text the cascade actually recovered plus how it was obtained.

data/*.json (raw scrape dumps) are left untouched — they stay the
regenerable, per-run record of what a scrape saw. data/corpus.json is
the derived, training-ready artifact; rerun this script after a fresh
scrape to refresh it. backend/pipeline/training_data.json (currently
dummy placeholder data) is not touched by this script either — that
file is populated by a later weak-labeling step that reads corpus.json.

Usage (from the Normify/ project root):
    python scripts/build_corpus.py            # all sources
    python scripts/build_corpus.py fssai       # one source
"""

import json
import sys
import time
from pathlib import Path

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from scrapers import pdf_extract
from scrapers.base_scraper import BaseScraper
from scripts.corpus import load_unique, is_pdf_url

DELAY = 1.0  # polite delay between PDF downloads
OUT_PATH = Path(__file__).parent.parent / "data" / "corpus.json"


class _Fetcher(BaseScraper):
    """Concrete BaseScraper so we can reuse safe_get()/fetch_pdf()."""

    def scrape(self):
        raise NotImplementedError


def _extract(row: dict) -> tuple[str, str, str, int]:
    """Return (text, method, quality, word_count) for one record."""
    url = row.get("url") or ""
    if is_pdf_url(url):
        result = _Fetcher().fetch_pdf(url)
        time.sleep(DELAY)
        return result.text, result.method, result.quality, result.word_count

    text = row.get("raw_text") or ""
    quality, words, _note = pdf_extract.score(text)
    return text, "html-embedded", quality, words


def build(source_filter: str = "") -> list[dict]:
    records = load_unique(source_filter)
    corpus = []

    for i, row in enumerate(records, 1):
        title = (row.get("title") or "")[:55]
        text, method, quality, words = _extract(row)

        print(f"  [{i:>3}/{len(records)}] {quality:<9} {method:<14} {words:>5}w  {title}")

        corpus.append({
            "title": row.get("title") or "",
            "url": row.get("url") or "",
            "source": row.get("source") or "",
            "scraped_at": row.get("scraped_at") or "",
            "date_str": row.get("date_str") or "",
            "content_type": row.get("content_type") or "",
            "is_noise": bool(row.get("is_noise", False)),
            "raw_text": text,
            "extraction_method": method,
            "extraction_quality": quality,
            "extraction_words": words,
        })

    return corpus


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else ""

    print("=" * 72)
    print("  Normify — Building corpus.json")
    print(f"  tiers available : {pdf_extract.available_tiers()}")
    print("-" * 72)

    corpus = build(source)

    OUT_PATH.parent.mkdir(exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(corpus, f, indent=2, ensure_ascii=False)

    good = sum(1 for r in corpus if r["extraction_quality"] == "good")
    regulatory = [r for r in corpus if not r["is_noise"]]
    regulatory_good = sum(1 for r in regulatory if r["extraction_quality"] == "good")

    print("-" * 72)
    print(f"  documents written            : {len(corpus)}")
    print(f"  good extraction               : {good} / {len(corpus)}")
    print(f"  regulatory AND well-extracted : {regulatory_good} / {len(regulatory) or 1}")
    print(f"  saved to: {OUT_PATH}")
    print("=" * 72)


if __name__ == "__main__":
    main()
