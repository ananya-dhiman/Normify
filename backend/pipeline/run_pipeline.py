"""
NLP Pipeline Runner  —  Stage 02 (Eval 1: TF-IDF + Logistic Regression)
------------------------------------------------------------------------
Loads dummy_policies.json, runs each policy through:
  1. Deduplicator      → skip if duplicate
  2. TF-IDF Classifier → assign category + confidence (ML model)
  3. Urgency Scorer    → assign urgency level + score
  4. Summariser        → generate extractive summary

Run from backend/ directory:
    python pipeline/run_pipeline.py
"""
import json
import sys
from pathlib import Path

# Allow importing sibling packages
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.tfidf_classifier import classify, train as train_model, MODEL_PATH
from pipeline.deduplicator import Deduplicator
from pipeline.summariser import summarise
from pipeline.urgency import score_urgency

DUMMY_DATA = Path(__file__).parent / "dummy_policies.json"


def run():
    # ── Step 0: Ensure TF-IDF model is trained ───────────────────────────────
    if not MODEL_PATH.exists():
        print("[INFO] No trained model found — training TF-IDF + LogReg now...")
        train_model(verbose=True)
    else:
        print(f"[INFO] Loaded pre-trained TF-IDF model from: {MODEL_PATH}")

    with open(DUMMY_DATA, encoding="utf-8") as f:
        policies = json.load(f)

    dedup = Deduplicator()
    results = []

    print(f"\n{'='*70}")
    print(f"  NORMIFY — NLP Pipeline  |  TF-IDF + Logistic Regression  |  {len(policies)} policies")
    print(f"{'='*70}\n")

    for policy in policies:
        title = policy["title"]
        body = policy["raw_text"]

        # 1. Deduplication
        if dedup.is_duplicate(title, body):
            print(f"[DUPLICATE ✗] {title[:60]}")
            continue

        # 2. Classification
        cls = classify(body)
        category_label = cls.category_label if cls else "Unclassified"
        category_id    = cls.category_id    if cls else "unknown"
        confidence     = cls.confidence     if cls else 0.0
        keywords       = cls.matched_keywords if cls else []

        # 3. Urgency
        urgency_label, urgency_score = score_urgency(body)

        # 4. Summary
        summary = summarise(body, n_sentences=2)

        result = {
            "id": policy["id"],
            "title": title,
            "portal": policy["portal"],
            "category": category_label,
            "category_id": category_id,
            "confidence": confidence,
            "matched_keywords": keywords,
            "urgency": urgency_label,
            "urgency_score": urgency_score,
            "summary": summary,
        }
        results.append(result)

        urgency_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}.get(urgency_label, "⚪")
        print(f"[OK ✓] {title[:55]:<55}")
        print(f"       portal   : {policy['portal']}")
        print(f"       category : {category_label} (conf={confidence:.2f})")
        print(f"       urgency  : {urgency_emoji} {urgency_label.upper()} ({urgency_score})")
        print(f"       keywords : {', '.join(keywords[:4])}")
        print(f"       summary  : {summary[:120]}...")
        print()

    print(f"{'='*70}")
    print(f"  Processed : {len(results)} unique | Skipped : {len(policies) - len(results)} duplicates")
    print(f"{'='*70}\n")

    # Save results
    out_path = Path(__file__).parent / "pipeline_output.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Results saved to: {out_path}\n")


if __name__ == "__main__":
    run()
