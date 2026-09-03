"""
NLP Pipeline Runner  —  Stage 02 (Eval 2: DistilBERT + T5)
------------------------------------------------------------------------
Loads dummy_policies.json, runs each policy through:
  1. Deduplicator      → skip if duplicate
  2. DistilBERT Classifier → assign category + confidence (Transformer model)
  3. Urgency Scorer    → assign urgency level + score
  4. T5 Summariser     → generate abstractive summary

Run from backend/ directory:
    python pipeline/run_pipeline.py
"""
import json
import sys
from pathlib import Path

# Allow importing sibling packages
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.bert_classifier import classify, train as train_model, MODEL_DIR
from pipeline.obligation_classifier import classify as classify_obligation, train as train_obligation_model, MODEL_DIR as OBLIGATION_MODEL_DIR
from pipeline.deduplicator import Deduplicator
from pipeline.summariser import summarise
from pipeline.urgency import score_urgency

DUMMY_DATA = Path(__file__).parent / "dummy_policies.json"


def run():
    # ── Step 0: Ensure BERT model is trained ────────────────────────────────
    if not MODEL_DIR.exists():
        print("[INFO] No trained model found — training DistilBERT now (this may take a few minutes)...")
        train_model(epochs=2, verbose=True)
    else:
        print(f"[INFO] Loaded pre-trained DistilBERT model from: {MODEL_DIR}")

    if not OBLIGATION_MODEL_DIR.exists():
        print("[INFO] No trained obligation model found — training now (this may take a while)...")
        train_obligation_model(epochs=2, verbose=True)
    else:
        print(f"[INFO] Loaded pre-trained obligation model from: {OBLIGATION_MODEL_DIR}")

    with open(DUMMY_DATA, encoding="utf-8") as f:
        policies = json.load(f)

    dedup = Deduplicator()
    results = []

    print(f"\n{'='*80}")
    print(f"  NORMIFY — NLP Pipeline  |  DistilBERT + T5 Transformers  |  {len(policies)} policies")
    print(f"{'='*80}\n")

    for policy in policies:
        title = policy["title"]
        body = policy["raw_text"]

        # 1. Deduplication
        if dedup.is_duplicate(title, body):
            print(f"[DUPLICATE] {title[:60]}")
            continue

        # 2. Classification
        cls = classify(body)
        category_label = cls.category_label if cls else "Unclassified"
        category_id    = cls.category_id    if cls else "unknown"
        confidence     = cls.confidence     if cls else 0.0
        keywords       = cls.matched_keywords if cls else []

        # 3. Urgency
        urgency_label, urgency_score = score_urgency(body)

        # 4. Obligation (does this create a compliance duty?)
        obl = classify_obligation(body)
        obligation_label = obl.label if obl else "unknown"
        obligation_confidence = obl.confidence if obl else 0.0

        # 5. Summary
        summary = summarise(body, use_llm=True, max_tokens=150)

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
            "obligation": obligation_label,
            "obligation_confidence": obligation_confidence,
            "summary": summary,
        }
        results.append(result)

        urgency_emoji = {"critical": "CRITICAL", "high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(urgency_label, "NONE")
        print(f"[OK] {title[:55]:<55}")
        print(f"       portal     : {policy['portal']}")
        print(f"       category   : {category_label} (conf={confidence:.2f})")
        print(f"       urgency    : {urgency_emoji} ({urgency_score})")
        print(f"       obligation : {obligation_label} (conf={obligation_confidence:.2f})")
        print(f"       summary    : {summary[:120]}...")
        print()

    print(f"{'='*80}")
    print(f"  Processed : {len(results)} unique | Skipped : {len(policies) - len(results)} duplicates")
    print(f"{'='*80}\n")

    # Save results
    out_path = Path(__file__).parent / "pipeline_output.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Results saved to: {out_path}\n")


if __name__ == "__main__":
    run()
