"""
build_distilbert_dataset.py — Synthesize DistilBERT training dataset from Bare Laws & Scrapes.

Processes all statutory Bare Laws (GST, MCA, FSSAI) and live scraper datasets,
each merged into one consolidated file per regulator under data/:
  1. data/Data_GST.json["bare_law"] (233k words) -> tax_compliance
  2. data/Data_MCA.json["bare_law"] (167k words) -> corporate_governance / financial_reporting
  3. data/Data_Fssai.json["bare_law"] (188k words) -> environmental / health & safety compliance
  4. Data_*.json["scraped"] (FSSAI, GST, MCA live advisories & circulars)

Chunks text into paragraph/clause units (50-250 words) suitable for DistilBERT's
512-token context window and writes to backend/pipeline/training_data.json.
"""

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

DATA_DIR = PROJECT_ROOT / "data"
TRAINING_FILE = PROJECT_ROOT / "backend" / "pipeline" / "training_data.json"


def chunk_text(text: str, target_words: int = 120, overlap_words: int = 20) -> list[str]:
    """Split long legal text into overlapping paragraph chunks for BERT."""
    words = text.split()
    if len(words) < 25:
        return []
    if len(words) <= target_words:
        return [" ".join(words)]

    chunks = []
    step = target_words - overlap_words
    for i in range(0, len(words), step):
        chunk = " ".join(words[i:i + target_words])
        if len(chunk.split()) >= 30:
            chunks.append(chunk)
    return chunks


def process_gst() -> list[dict]:
    """Generate tax_compliance training samples from GST Bare Law."""
    gst_path = DATA_DIR / "Data_GST.json"
    if not gst_path.exists():
        return []

    samples = []
    with open(gst_path, encoding="utf-8") as f:
        data = json.load(f).get("bare_law", {})

    for page in data.get("pages", []):
        text = page.get("text", "")
        if not text or len(text.split()) < 30:
            continue
        for chunk in chunk_text(text):
            samples.append({
                "text": f"GST Bare Law provision: {chunk}",
                "label": "tax_compliance",
            })

    print(f"[Dataset] Generated {len(samples):,} samples from GST Bare Law.")
    return samples


def process_mca() -> list[dict]:
    """Generate corporate_governance & financial_reporting samples from MCA."""
    mca_path = DATA_DIR / "Data_MCA.json"
    if not mca_path.exists():
        return []

    samples = []
    with open(mca_path, encoding="utf-8") as f:
        data = json.load(f).get("bare_law", {})

    fin_keywords = re.compile(r"\b(financial statement|balance sheet|profit and loss|auditor|audit|accounts|dividend|books of account)\b", re.IGNORECASE)

    for page in data.get("pages", []):
        text = page.get("text", "")
        if not text or len(text.split()) < 30:
            continue
        for chunk in chunk_text(text):
            label = "financial_reporting" if fin_keywords.search(chunk) else "corporate_governance"
            samples.append({
                "text": f"Companies Act 2013 provision: {chunk}",
                "label": label,
            })

    print(f"[Dataset] Generated {len(samples):,} samples from MCA Companies Act.")
    return samples


def process_fssai() -> list[dict]:
    """Generate environmental / food safety samples from FSSAI."""
    fssai_path = DATA_DIR / "Data_Fssai.json"
    if not fssai_path.exists():
        return []

    samples = []
    with open(fssai_path, encoding="utf-8") as f:
        data = json.load(f).get("bare_law", {})

    for comp in data.get("compendiums", []):
        for page in comp.get("pages", []):
            text = page.get("text", "")
            if not text or len(text.split()) < 30:
                continue
            for chunk in chunk_text(text):
                samples.append({
                    "text": f"Food Safety and Standards statutory rule: {chunk}",
                    "label": "environmental",
                })

    print(f"[Dataset] Generated {len(samples):,} samples from FSSAI Bare Laws.")
    return samples


def main() -> None:
    print("=" * 72)
    print("  Normify — Building DistilBERT Training Dataset from Bare Laws")
    print("=" * 72)

    gst_samples = process_gst()
    mca_samples = process_mca()
    fssai_samples = process_fssai()

    all_bare_samples = gst_samples + mca_samples + fssai_samples

    # Load existing baseline training data if present
    existing_samples = []
    if TRAINING_FILE.exists():
        try:
            with open(TRAINING_FILE, encoding="utf-8") as f:
                existing_samples = json.load(f)
            print(f"[Dataset] Loaded {len(existing_samples):,} existing baseline samples.")
        except Exception as e:
            print(f"[Dataset] Error loading existing training file: {e}")

    # Combine
    combined = existing_samples + all_bare_samples
    print("-" * 72)
    print(f"[Dataset] Total combined dataset: {len(combined):,} training samples.")

    TRAINING_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(TRAINING_FILE, "w", encoding="utf-8") as f:
        json.dump(combined, f, indent=2, ensure_ascii=False)

    print(f"[Dataset] Successfully wrote enriched dataset to: {TRAINING_FILE}")
    print("=" * 72)


if __name__ == "__main__":
    main()
