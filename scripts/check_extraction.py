"""
check_extraction.py — Measure real text quality across the whole scraped corpus.

Not every source needs the PDF cascade: GST advisories come with their
body text already embedded in the page HTML (see gst_scraper.py), and
that text is frequently as good as or better than what the linked PDF
would give. So the rule here is:

  - record has a PDF link  -> download it, run the pdf_extract cascade
  - record has no PDF link -> score the raw_text the scraper already
                               captured, as-is

Either way every unique document gets one quality verdict, which is what
"how much training data do we actually have" needs to answer.

Usage (from the Normify/ project root):
    python scripts/check_extraction.py            # all sources
    python scripts/check_extraction.py fssai      # one source
    python scripts/check_extraction.py fssai 10   # cap the sample size
"""

import collections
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


class _Fetcher(BaseScraper):
    """Concrete BaseScraper so we can reuse safe_get()/fetch_pdf()."""

    def scrape(self):
        raise NotImplementedError


def _evaluate(row: dict) -> tuple[str, int, str]:
    """Return (method, word_count, quality) for one record."""
    url = row.get("url") or ""
    if is_pdf_url(url):
        result = _Fetcher().fetch_pdf(url)
        time.sleep(DELAY)
        return result.method, result.word_count, result.quality

    quality, words, note = pdf_extract.score(row.get("raw_text") or "")
    return "html-embedded", words, quality


def main() -> None:
    source = sys.argv[1] if len(sys.argv) > 1 else ""
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0

    tiers = pdf_extract.available_tiers()
    print("=" * 72)
    print("  Normify — Corpus quality check")
    print("=" * 72)
    print(f"  tiers available : {tiers}")
    for name, ok in tiers.items():
        if not ok:
            hint = {
                "pymupdf": "pip install pymupdf",
                "ocr": "pip install pytesseract pillow  (+ tesseract binary, hin+eng data)",
            }.get(name)
            if hint:
                print(f"  {name} OFF -> {hint}")

    records = load_unique(source)
    pdf_count = sum(1 for r in records if is_pdf_url(r.get("url") or ""))
    if limit:
        records = records[:limit]
    print(f"  unique documents : {len(records)}")
    print(f"  via PDF cascade  : {pdf_count}")
    print(f"  via embedded HTML: {len(records) - pdf_count}")
    print("-" * 72)

    stats = collections.Counter()
    methods = collections.Counter()
    failures = []
    evaluated = []  # (row, quality) — reused below instead of rescoring

    for i, row in enumerate(records, 1):
        title = (row.get("title") or "")[:55]
        source_tag = row.get("source", "?")
        method, words, quality = _evaluate(row)
        evaluated.append((row, quality))

        stats[quality] += 1
        methods[method] += 1
        if quality != "good":
            failures.append((source_tag, title, quality))

        noise_tag = row.get("content_type", "regulatory")
        flag = {"good": "OK  ", "degraded": "WARN", "failed": "FAIL"}[quality]
        print(f"  [{i:>3}/{len(records)}] {flag} {method:<14} "
              f"{words:>5}w  {source_tag:<6} {noise_tag:<13} {title}")

    total = max(len(records), 1)
    print("-" * 72)
    print(f"  good     : {stats['good']:>3} / {total}  ({100*stats['good']/total:.0f}%)")
    print(f"  degraded : {stats['degraded']:>3} / {total}")
    print(f"  failed   : {stats['failed']:>3} / {total}")
    print(f"  by method: {dict(methods)}")

    if failures:
        print("-" * 72)
        print("  Not usable for training:")
        for source_tag, title, quality in failures:
            print(f"    {quality:<9} {source_tag:<6} {title}")

    # The number that actually matters: regulatory AND well-extracted.
    regulatory = [(r, q) for r, q in evaluated if not r.get("is_noise")]
    regulatory_good = sum(1 for _, q in regulatory if q == "good")
    print("-" * 72)
    print(f"  regulatory documents         : {len(regulatory)} / {total}")
    print(f"  regulatory AND well-extracted: {regulatory_good} / {len(regulatory) or 1}"
          f"  <- usable training/demo corpus")
    print("=" * 72)


if __name__ == "__main__":
    main()
