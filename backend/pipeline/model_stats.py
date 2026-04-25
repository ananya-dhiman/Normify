"""
Model Statistics & Evaluation
-----------------------------
Evaluates the fine-tuned DistilBERT model on the training data 
to provide accuracy, precision, recall, and F1-score.
"""

import json
import torch
import numpy as np
from pathlib import Path
from sklearn.metrics import classification_report, accuracy_score
from transformers import pipeline
import sys

# Allow importing sibling packages
_BASE = Path(__file__).parent
sys.path.insert(0, str(_BASE.parent))

from pipeline.bert_classifier import MODEL_DIR, TRAINING_DATA, CATEGORY_LABELS

def run_stats():
    if not MODEL_DIR.exists():
        print(f"[ERROR] No trained model found at {MODEL_DIR}. Please run run_pipeline.py first.")
        return

    print(f"\n{'='*65}")
    print("  NORMIFY — Model Statistics (DistilBERT)")
    print(f"{'='*65}")

    # Load data
    with open(TRAINING_DATA, encoding="utf-8") as f:
        data = json.load(f)
    
    texts = [d["text"] for d in data]
    true_labels = [d["label"] for d in data]

    print(f"  Total samples to evaluate : {len(texts)}")
    print(f"  Model path                : {MODEL_DIR}")
    print("-" * 65)

    # Load pipeline
    print("  Loading model and running inference...")
    pipe = pipeline(
        "text-classification", 
        model=str(MODEL_DIR), 
        tokenizer=str(MODEL_DIR),
        device=0 if torch.cuda.is_available() else -1
    )

    # Run inference
    predictions = pipe(texts, truncation=True, padding=True, batch_size=8)
    pred_labels = [p['label'] for p in predictions]
    confidences = [p['score'] for p in predictions]

    # Calculate overall accuracy
    acc = accuracy_score(true_labels, pred_labels)
    avg_conf = np.mean(confidences)

    print("-" * 65)
    print(f"  Overall Accuracy : {acc*100:.2f}%")
    print(f"  Average Confidence: {avg_conf*100:.2f}%")
    print("-" * 65)
    print("\nClassification Report:\n")

    # Filter category labels to only include those present in the evaluation
    unique_labels = sorted(list(set(true_labels) | set(pred_labels)))
    target_names = [CATEGORY_LABELS.get(l, l) for l in unique_labels]

    print(classification_report(
        true_labels, 
        pred_labels, 
        target_names=target_names,
        labels=unique_labels,
        zero_division=0
    ))
    print("=" * 65 + "\n")

if __name__ == "__main__":
    run_stats()
