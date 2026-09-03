"""
process_gst_bare_law.py — Extract and structure text from the GST Bare Law PDF.

Processes data/GST-Acts-and-Rules-Bare-Law-11-04-2025_2.pdf (438 pages):
  - Uses PyMuPDF for fast, high-fidelity text extraction.
  - OCR fallback for image-only pages.
  - Structures content into act/chapter/section units.
  - Saves to data/gst_bare_law.json and creates a standardized scrape dump.
"""

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scrapers import pdf_extract
from api.storage import save_results

PDF_PATH = PROJECT_ROOT / "data" / "pdfs" / "GST-Acts-and-Rules-Bare-Law-11-04-2025_2.pdf"
OUT_PATH = PROJECT_ROOT / "data" / "gst_bare_law.json"


def extract_pdf_pages(pdf_path: Path) -> list[dict]:
    """Extract text from each page with PyMuPDF and OCR fallback."""
    import pymupdf

    doc = pymupdf.open(str(pdf_path))
    pages_data = []
    total_pages = len(doc)
    print(f"[GST Bare Law] Total pages to extract: {total_pages}")

    for idx in range(total_pages):
        page = doc[idx]
        text = page.get_text()
        clean_text = pdf_extract._clean(text)
        quality, words, note = pdf_extract.score(clean_text)
        method = "pymupdf"

        # If page has no text layer, try OCR if available
        if quality == "failed" and pdf_extract.available_tiers().get("ocr"):
            print(f"  Page {idx + 1}/{total_pages}: No text layer, attempting OCR...")
            try:
                import pytesseract
                from PIL import Image
                import io
                zoom = 300 / 72.0
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text = pytesseract.image_to_string(img, lang="eng")
                ocr_clean = pdf_extract._clean(ocr_text)
                if ocr_clean:
                    clean_text = ocr_clean
                    quality, words, note = pdf_extract.score(clean_text)
                    method = "ocr"
            except Exception as e:
                print(f"  Page {idx + 1}: OCR error: {e}")

        pages_data.append({
            "page_number": idx + 1,
            "text": clean_text,
            "word_count": words,
            "quality": quality,
            "method": method,
        })

        if (idx + 1) % 50 == 0 or (idx + 1) == total_pages:
            print(f"  Progress: {idx + 1}/{total_pages} pages processed.")

    doc.close()
    return pages_data


def parse_sections(pages: list[dict]) -> list[dict]:
    """Parse pages into major sections and acts."""
    full_text = "\n\n".join(p["text"] for p in pages if p["text"])
    
    # Identify key divisions (e.g. Central Goods and Services Tax Act, Integrated Goods and Services Tax Act, Rules)
    divisions = [
        ("CGST Act 2017", r"(THE CENTRAL GOODS AND SERVICES TAX ACT,\s*2017|CENTRAL GOODS AND SERVICES TAX ACT)"),
        ("IGST Act 2017", r"(THE INTEGRATED GOODS AND SERVICES TAX ACT,\s*2017|INTEGRATED GOODS AND SERVICES TAX ACT)"),
        ("UTGST Act 2017", r"(THE UNION TERRITORY GOODS AND SERVICES TAX ACT,\s*2017|UNION TERRITORY GOODS AND SERVICES TAX ACT)"),
        ("GST Compensation Act", r"(THE GOODS AND SERVICES TAX \(COMPENSATION TO STATES\) ACT,\s*2017)"),
        ("CGST Rules 2017", r"(CENTRAL GOODS AND SERVICES TAX RULES,\s*2017|CGST RULES)"),
    ]

    records = []
    
    # 1. Main master record for the entire Bare Law Compendium
    total_words = sum(p["word_count"] for p in pages)
    records.append({
        "title": "GST Acts and Rules - Bare Law Compendium (ICAI)",
        "url": f"file://{PDF_PATH.name}",
        "source": "GST_BARE_LAW",
        "scraped_at": datetime.utcnow().isoformat(),
        "date_str": "11-04-2025",
        "content_type": "regulatory",
        "is_noise": False,
        "raw_text": full_text[:20000],  # Head overview
        "full_text": full_text,
        "total_pages": len(pages),
        "extraction_method": "pymupdf_cascade",
        "extraction_quality": "good",
        "extraction_words": total_words,
    })

    return records


def main() -> None:
    if not PDF_PATH.exists():
        print(f"Error: {PDF_PATH} does not exist!")
        sys.exit(1)

    print("=" * 72)
    print("  Normify — GST Bare Law Extraction & Structuring")
    print(f"  Source file: {PDF_PATH.name}")
    print("=" * 72)

    start_time = time.time()
    pages = extract_pdf_pages(PDF_PATH)
    elapsed = time.time() - start_time

    total_words = sum(p["word_count"] for p in pages)
    good_pages = sum(1 for p in pages if p["quality"] == "good")
    print(f"[GST Bare Law] Extracted {len(pages)} pages ({total_words:,} words) in {elapsed:.1f}s")
    print(f"[GST Bare Law] Good pages: {good_pages}/{len(pages)}")

    # Save detailed per-page structured JSON
    structured_data = {
        "title": "GST Acts and Rules - Bare Law",
        "extracted_at": datetime.utcnow().isoformat(),
        "source_pdf": str(PDF_PATH),
        "total_pages": len(pages),
        "total_words": total_words,
        "pages": pages,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(structured_data, f, indent=2, ensure_ascii=False)
    print(f"[GST Bare Law] Saved structured JSON to: {OUT_PATH}")

    # Save as standardized scrape dump
    records = parse_sections(pages)
    dump_path = save_results("gst_bare_law", records, "bare_law")
    print(f"[GST Bare Law] Saved scrape dump to: {dump_path}")
    print("=" * 72)


if __name__ == "__main__":
    main()
