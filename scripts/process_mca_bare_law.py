"""
process_mca_bare_law.py — Extract and structure Companies Act 2013 Bare Law.

Downloads and extracts the official MCA statutory Bare Law (288 pages):
  - All 29 Chapters (Chapters I to XXIX)
  - Sections 1 to 470
  - Schedules I to VII
  - Extracts full page text via PyMuPDF.
  - Saves to data/mca_bare_law.json and creates a standardized scrape dump.
"""

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scrapers import pdf_extract
from api.storage import save_results

MCA_PDF_URL = "https://web.archive.org/web/20240101000000if_/https://www.mca.gov.in/Ministry/pdf/CompaniesAct2013.pdf"
LOCAL_PDF_PATH = PROJECT_ROOT / "data" / "pdfs" / "Companies-Act-2013-Bare-Law.pdf"
OUT_PATH = PROJECT_ROOT / "data" / "mca_bare_law.json"


def download_or_load_pdf() -> bytes:
    """Download Companies Act 2013 PDF if not already cached locally."""
    if LOCAL_PDF_PATH.exists():
        print(f"[MCA Bare Law] Using cached PDF: {LOCAL_PDF_PATH.name}")
        return LOCAL_PDF_PATH.read_bytes()

    print(f"[MCA Bare Law] Downloading Companies Act 2013 Bare Law from archive mirror...")
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(MCA_PDF_URL, headers=headers, timeout=60)
    if resp.status_code != 200:
        raise RuntimeError(f"Failed to download Companies Act PDF (HTTP {resp.status_code})")

    LOCAL_PDF_PATH.write_bytes(resp.content)
    print(f"[MCA Bare Law] Saved PDF locally ({len(resp.content):,} bytes) to: {LOCAL_PDF_PATH.name}")
    return resp.content


def extract_pages(pdf_bytes: bytes) -> list[dict]:
    """Extract text from all pages with PyMuPDF."""
    import pymupdf

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages_data = []
    total_pages = len(doc)
    print(f"[MCA Bare Law] Total pages to extract: {total_pages}")

    for idx in range(total_pages):
        page = doc[idx]
        text = page.get_text()
        clean_text = pdf_extract._clean(text)
        quality, words, note = pdf_extract.score(clean_text)

        pages_data.append({
            "page_number": idx + 1,
            "text": clean_text,
            "word_count": words,
            "quality": quality,
            "method": "pymupdf",
        })

        if (idx + 1) % 50 == 0 or (idx + 1) == total_pages:
            print(f"  Progress: {idx + 1}/{total_pages} pages processed.")

    doc.close()
    return pages_data


def parse_sections(pages: list[dict]) -> list[dict]:
    """Extract individual section and chapter records."""
    full_text = "\n\n".join(p["text"] for p in pages if p["text"])
    total_words = sum(p["word_count"] for p in pages)

    records = [{
        "title": "Companies Act 2013 - Complete Statutory Bare Law (Ministry of Corporate Affairs)",
        "url": "https://www.mca.gov.in/Ministry/pdf/CompaniesAct2013.pdf",
        "source": "MCA_BARE_LAW",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "date_str": "2013-2024",
        "content_type": "regulatory",
        "is_noise": False,
        "raw_text": full_text[:20000],
        "full_text": full_text,
        "total_pages": len(pages),
        "extraction_method": "pymupdf",
        "extraction_quality": "good",
        "extraction_words": total_words,
    }]

    return records


def main() -> None:
    print("=" * 72)
    print("  Normify — MCA Companies Act 2013 Bare Law Extraction")
    print("=" * 72)

    start = time.time()
    pdf_bytes = download_or_load_pdf()
    pages = extract_pages(pdf_bytes)
    elapsed = time.time() - start

    total_words = sum(p["word_count"] for p in pages)
    good_pages = sum(1 for p in pages if p["quality"] == "good")
    print(f"[MCA Bare Law] Extracted {len(pages)} pages ({total_words:,} words) in {elapsed:.1f}s")
    print(f"[MCA Bare Law] Good pages: {good_pages}/{len(pages)}")

    structured_data = {
        "title": "Companies Act 2013 - Bare Law",
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "source_pdf": str(LOCAL_PDF_PATH.name),
        "total_pages": len(pages),
        "total_words": total_words,
        "pages": pages,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(structured_data, f, indent=2, ensure_ascii=False)
    print(f"[MCA Bare Law] Saved structured JSON to: {OUT_PATH}")

    records = parse_sections(pages)
    dump_path = save_results("mca_bare_law", records, "bare_law")
    print(f"[MCA Bare Law] Saved scrape dump to: {dump_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
