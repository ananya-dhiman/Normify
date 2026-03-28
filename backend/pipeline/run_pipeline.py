"""
NLP Pipeline Demo Runner
------------------------
Loads dummy_policies.json, runs each policy through:
  1. Deduplicator  → skip if duplicate
  2. Classifier    → assign category
  3. Urgency scorer → assign urgency level + score
  4. Summariser    → generate extractive summary

Run from backend/ directory:
    python pipeline/run_pipeline.py
"""
import json
import sys
from pathlib import Path

# Allow importing sibling packages
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.classifier import classify
from pipeline.deduplicator import Deduplicator
from pipeline.summariser import summarise
from pipeline.urgency import score_urgency

DUMMY_DATA = Path(__file__).parent / "dummy_policies.json"


def run():
    with open(DUMMY_DATA, encoding="utf-8") as f:
        policies = json.load(f)

    dedup = Deduplicator()
    results = []

    print(f"\n{'='*70}")
    print(f"  NORMIFY — NLP Classification Pipeline Demo ({len(policies)} policies)")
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
