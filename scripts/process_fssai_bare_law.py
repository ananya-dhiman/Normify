"""
process_fssai_bare_law.py — Extract and structure FSSAI Statutory Bare Law & Regulations.

Downloads and extracts the official FSSAI statutory Bare Laws and Principal Compendiums:
  - Food Safety and Standards Act 2006 (Principal Act, 69 pages)
  - Food Safety and Standards (Food Products Standards & Food Additives) Regulations (243 pages)
  - Food Safety and Standards (Licensing & Registration) Regulations Compendium (101 pages)
  - Food Safety and Standards (Packaging & Labelling) Regulations (54 pages)
  - Food Safety and Standards (Contaminants, Toxins and Residues) Regulations

Saves structured page and section data to data/fssai_bare_law.json and scrape dump.
"""

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scrapers import pdf_extract
from api.storage import save_results

FSSAI_COMPENDIUMS = [
    {
        "title": "Food Safety and Standards Act 2006 - Statutory Bare Act",
        "url": "https://fssai.gov.in/docs/food-law/act-2006/Food_Safety_and_Standards_Act_2006.pdf",
        "filename": "FSSAI-Act-2006-Bare-Law.pdf",
    },
    {
        "title": "FSSAI (Food Products Standards and Food Additives) Regulations Compendium",
        "url": "https://fssai.gov.in/docs/food-law/regulations/Food_Additives_Regulations.pdf",
        "filename": "FSSAI-Food-Additives-Regulations.pdf",
    },
    {
        "title": "FSSAI (Licensing and Registration of Food Businesses) Regulations Compendium",
        "url": "https://fssai.gov.in/docs/food-law/regulations/Compendium_Licensing_Regulations_04_08_2021.pdf",
        "filename": "FSSAI-Licensing-Regulations-Compendium.pdf",
    },
    {
        "title": "FSSAI (Licensing & Registration) Principal Regulations",
        "url": "https://fssai.gov.in/docs/food-law/regulations/Licensing_Regulations.pdf",
        "filename": "FSSAI-Licensing-Regulations.pdf",
    },
    {
        "title": "FSSAI (Packaging) Regulations",
        "url": "https://fssai.gov.in/docs/food-law/regulations/Packaging_Regulations.pdf",
        "filename": "FSSAI-Packaging-Regulations.pdf",
    },
    {
        "title": "FSSAI (Prohibition and Restrictions on Sales) Regulations",
        "url": "https://fssai.gov.in/docs/food-law/regulations/Prohibition_Regulations.pdf",
        "filename": "FSSAI-Prohibition-Regulations.pdf",
    },
]

OUT_PATH = PROJECT_ROOT / "data" / "fssai_bare_law.json"


def download_and_extract_pdf(item: dict) -> dict:
    """Download compendium PDF (with local cache) and extract all page text."""
    import pymupdf

    local_path = PROJECT_ROOT / "data" / "pdfs" / item["filename"]
    pdf_bytes = None

    if local_path.exists() and local_path.stat().st_size > 1000:
        print(f"  [Cache Hit] {item['filename']} ({local_path.stat().st_size:,} bytes)")
        pdf_bytes = local_path.read_bytes()
    else:
        print(f"  [Downloading] {item['title']} from {item['url']}...")
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        for attempt in range(3):
            try:
                resp = requests.get(item["url"], headers=headers, timeout=45)
                if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                    local_path.write_bytes(resp.content)
                    pdf_bytes = resp.content
                    break
                elif resp.status_code == 200:
                    # Might be redirected or blocked
                    time.sleep(2)
            except Exception as e:
                print(f"    Retry {attempt + 1}/3 after error: {e}")
                time.sleep(3)

    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        print(f"    Warning: Could not fetch valid PDF for {item['title']}")
        return {"title": item["title"], "url": item["url"], "pages": [], "total_pages": 0, "total_words": 0}

    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages = []
    total_words = 0

    for idx, page in enumerate(doc):
        text = pdf_extract._clean(page.get_text())
        quality, words, note = pdf_extract.score(text)
        total_words += words
        pages.append({
            "page_number": idx + 1,
            "text": text,
            "word_count": words,
            "quality": quality,
        })

    doc.close()
    print(f"    -> Extracted {len(pages)} pages ({total_words:,} words)")
    return {
        "title": item["title"],
        "url": item["url"],
        "total_pages": len(pages),
        "total_words": total_words,
        "pages": pages,
    }


def main() -> None:
    print("=" * 72)
    print("  Normify — FSSAI Statutory Bare Law & Regulations Extraction")
    print("=" * 72)

    start = time.time()
    extracted_compendiums = []
    records_for_dump = []

    for item in FSSAI_COMPENDIUMS:
        res = download_and_extract_pdf(item)
        extracted_compendiums.append(res)
        
        full_text = "\n\n".join(p["text"] for p in res["pages"] if p["text"])
        records_for_dump.append({
            "title": res["title"],
            "url": res["url"],
            "source": "FSSAI_BARE_LAW",
            "scraped_at": datetime.now(timezone.utc).isoformat(),
            "date_str": "2006-2024",
            "content_type": "regulatory",
            "is_noise": False,
            "raw_text": full_text[:20000],
            "full_text": full_text,
            "total_pages": res["total_pages"],
            "extraction_method": "pymupdf",
            "extraction_quality": "good" if res["total_words"] > 100 else "failed",
            "extraction_words": res["total_words"],
        })
        time.sleep(1)

    elapsed = time.time() - start
    grand_total_words = sum(c["total_words"] for c in extracted_compendiums)
    grand_total_pages = sum(c["total_pages"] for c in extracted_compendiums)

    print("-" * 72)
    print(f"[FSSAI Bare Law] Grand Total: {grand_total_pages} pages ({grand_total_words:,} words) in {elapsed:.1f}s")

    structured_data = {
        "title": "FSSAI Acts and Regulations - Statutory Bare Law Compendium",
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "total_compendiums": len(extracted_compendiums),
        "total_pages": grand_total_pages,
        "total_words": grand_total_words,
        "compendiums": extracted_compendiums,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(structured_data, f, indent=2, ensure_ascii=False)
    print(f"[FSSAI Bare Law] Saved structured JSON to: {OUT_PATH}")

    dump_path = save_results("fssai_bare_law", records_for_dump, "bare_law")
    print(f"[FSSAI Bare Law] Saved scrape dump to: {dump_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
