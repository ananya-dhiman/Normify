"""
TF-IDF + Logistic Regression Policy Classifier
-----------------------------------------------
Stage 02 (Eval 1 — Baseline) as specified in Normify NLP design doc.

  • Vectorises policy text with TF-IDF (unigrams + bigrams, top 5000 features)
  • Trains a Logistic Regression model across 8 regulatory categories
  • Evaluates on a held-out 20% test split and prints a classification report
  • Exposes classify() for use in run_pipeline.py

Run standalone to retrain:
    python pipeline/tfidf_classifier.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

# ── Paths ─────────────────────────────────────────────────────────────────────
_BASE         = Path(__file__).parent
TRAINING_DATA = _BASE / "training_data.json"
MODEL_PATH    = _BASE / "tfidf_model.joblib"

# ── Category metadata (id → human label) ──────────────────────────────────────
CATEGORY_LABELS: dict[str, str] = {
    "data_privacy":         "Data Privacy & Protection",
    "financial_reporting":  "Financial Reporting & Disclosure",
    "environmental":        "Environmental Compliance",
    "labour_law":           "Labour & Employment Law",
    "corporate_governance": "Corporate Governance",
    "tax_compliance":       "Tax & GST Compliance",
    "cybersecurity":        "Cybersecurity & IT Compliance",
    "anti_corruption":      "Anti-Corruption & AML",
}


# ── Result dataclass (same shape as old classifier for drop-in compatibility) ──
@dataclass
class ClassificationResult:
    category_id:      str
    category_label:   str
    confidence:       float          # highest class probability (0-1)
    matched_keywords: list[str]      # not used by TF-IDF; kept for API compat


# ── Build & train the sklearn Pipeline ────────────────────────────────────────

def _load_training_data() -> tuple[list[str], list[str]]:
    with open(TRAINING_DATA, encoding="utf-8") as f:
        rows = json.load(f)
    texts  = [r["text"]  for r in rows]
    labels = [r["label"] for r in rows]
    return texts, labels


def train(random_state: int = 42, test_size: float = 0.20, verbose: bool = True
          ) -> Pipeline:
    """
    Train TF-IDF + Logistic Regression, evaluate on held-out test set,
    save the model to disk, and return the fitted Pipeline.
    """
    texts, labels = _load_training_data()
    total = len(texts)

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels,
        test_size=test_size,
        random_state=random_state,
        stratify=labels,
    )

    n_train = len(X_train)
    n_test  = len(X_test)

    if verbose:
        print("\n" + "=" * 65)
        print("  NORMIFY — TF-IDF + Logistic Regression  (Stage 02 Eval 1)")
        print("=" * 65)
        print(f"  Total labeled samples : {total}")
        print(f"  Training set          : {n_train}  ({100*(1-test_size):.0f}%)")
        print(f"  Test set              : {n_test}   ({100*test_size:.0f}%)")
        print(f"  Categories            : {len(CATEGORY_LABELS)}")
        print("=" * 65)

    # Build sklearn Pipeline: TF-IDF → LogReg
    model = Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),     # unigrams + bigrams
            max_features=5_000,     # top 5k TF-IDF features
            sublinear_tf=True,      # replace raw TF with 1+log(TF)
            min_df=1,
        )),
        ("clf", LogisticRegression(
            max_iter=1_000,
            C=5.0,
            solver="lbfgs",
            multi_class="multinomial",
            random_state=random_state,
        )),
    ])

    model.fit(X_train, y_train)

    # ── Evaluation ────────────────────────────────────────────────────────────
    y_pred = model.predict(X_test)
    acc    = accuracy_score(y_test, y_pred)

    if verbose:
        print(f"\n  Test Accuracy : {acc*100:.1f}%\n")
        print(classification_report(
            y_test, y_pred,
            target_names=[CATEGORY_LABELS[l] for l in sorted(set(labels))],
            zero_division=0,
        ))
        print("=" * 65 + "\n")

    # ── Persist model ─────────────────────────────────────────────────────────
    joblib.dump(model, MODEL_PATH)
    if verbose:
        print(f"  Model saved → {MODEL_PATH}\n")

    return model


# ── Load (or train) the persisted model ───────────────────────────────────────

def _get_model() -> Pipeline:
    """Load from disk; auto-train if the model file does not exist."""
    if not MODEL_PATH.exists():
        return train(verbose=True)
    return joblib.load(MODEL_PATH)


# ── Public classify() API ─────────────────────────────────────────────────────

def classify(text: str) -> Optional[ClassificationResult]:
    """
    Classify a policy text using the trained TF-IDF + Logistic Regression model.
    Returns ClassificationResult or None if the model has no prediction.
    """
    model = _get_model()

    proba   = model.predict_proba([text])[0]          # shape: (n_classes,)
    classes = model.classes_                           # ordered by model
    best_idx   = int(np.argmax(proba))
    best_label = classes[best_idx]
    confidence = float(proba[best_idx])

    return ClassificationResult(
        category_id      = best_label,
        category_label   = CATEGORY_LABELS.get(best_label, best_label),
        confidence       = round(confidence, 4),
        matched_keywords = [],          # TF-IDF doesn't expose matched keywords
    )


# ── Standalone entry point ────────────────────────────────────────────────────

if __name__ == "__main__":
    # Force retrain when run directly
    if MODEL_PATH.exists():
        MODEL_PATH.unlink()
    train(verbose=True)
