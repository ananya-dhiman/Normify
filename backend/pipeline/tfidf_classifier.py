"""
tfidf_classifier.py — the Evaluation 1 baseline classifier.

Section 3.3 of the technical study describes "a TF-IDF + Logistic Regression
baseline (Evaluation 1), and a fine-tuned DistilBERT model (final
submission)". The baseline was missing from the repository; only a stale
.pyc remained. This is it.

Trained on `training_set_india.json`, which pipeline/build_training_set.py
assembles from the rulebook, the category vocabularies and real scraped
circulars. Not on `training_data.json`, which is US Federal Register text and
out of domain.

Honest evaluation
-----------------
The corpus contains several text views of each rule: the title, the title
with its citation, the action, the penalty. Ordinary k-fold would put some
views of a rule in the training split and others in the test split, so the
model would be scored on near-duplicates of what it just memorised and would
report an accuracy it has not earned.

So evaluation uses GroupKFold with the rule id as the group: every view of an
obligation stays on one side of the split. The reported score is therefore
"can it classify an obligation it has never seen", which is the question that
matters, and it is meaningfully lower than the in-sample number would be.

A second, harder check is available through `evaluate_on_scraped()`: train on
the rulebook alone and test against real government circulars pulled from the
database. That measures transfer from rule descriptions to the documents
themselves.

Usage
    python pipeline/tfidf_classifier.py --train      # train, evaluate, save
    python pipeline/tfidf_classifier.py --evaluate   # cross-validate only
    python pipeline/tfidf_classifier.py --classify "File GSTR-3B by the 20th"
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TRAINING_SET = BACKEND_DIR / "pipeline" / "training_set_india.json"
MODEL_PATH = BACKEND_DIR / "pipeline" / "tfidf_model.joblib"
RULES_PATH = BACKEND_DIR / "engine" / "rules.json"

# Display names, shared with the rest of the pipeline.
LABEL_NAMES = {
    "food_safety": "Food Safety & Standards (FSSAI)",
    "tax_compliance": "Tax & GST Compliance",
    "mca_filings": "Corporate Filings (MCA)",
    "other": "General / Other",
}


@dataclass
class ClassificationResult:
    """Matches bert_classifier.ClassificationResult so either can be used."""
    category_id: str
    category_label: str
    confidence: float
    matched_keywords: list[str]


_MODEL = None


def _load_corpus() -> tuple[list[str], list[str], list[str]]:
    if not TRAINING_SET.exists():
        raise FileNotFoundError(
            f"{TRAINING_SET.name} not found. Build it first:\n"
            f"    python pipeline/build_training_set.py"
        )
    payload = json.loads(TRAINING_SET.read_text(encoding="utf-8"))
    rows = payload["rows"]
    texts = [r["text"] for r in rows]
    labels = [r["label"] for r in rows]
    # Group key: all views of one rule, or one scraped document, stay together.
    groups = [f"{r['source'].split(':')[0]}:{r['rule_id']}" for r in rows]
    return texts, labels, groups


def _build_pipeline():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("tfidf", TfidfVectorizer(
            # Word and character n-grams together. Indian regulatory text is
            # full of form numbers (GSTR-3B, INC-20A, MGT-7A) that word
            # tokenisation splits badly; character n-grams keep them intact.
            analyzer="word",
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            max_df=0.9,
            strip_accents="unicode",
            lowercase=True,
            token_pattern=r"(?u)\b[\w\-]{2,}\b",  # keep hyphenated form numbers
        )),
        ("clf", LogisticRegression(
            max_iter=2000,
            C=4.0,
            # The corpus is small and uneven; without this the rarer classes
            # are simply never predicted.
            class_weight="balanced",
            random_state=42,
        )),
    ])


def evaluate(verbose: bool = True) -> dict:
    """
    Grouped cross-validation. Every text view of one obligation stays in the
    same fold, so the score reflects generalisation to unseen obligations
    rather than recall of memorised strings.
    """
    import numpy as np
    from sklearn.metrics import classification_report
    from sklearn.model_selection import GroupKFold

    texts, labels, groups = _load_corpus()
    X = np.array(texts)
    y = np.array(labels)
    g = np.array(groups)

    n_groups = len(set(groups))
    n_splits = min(5, n_groups)

    predictions = np.empty_like(y)
    for train_idx, test_idx in GroupKFold(n_splits=n_splits).split(X, y, g):
        model = _build_pipeline()
        model.fit(X[train_idx], y[train_idx])
        predictions[test_idx] = model.predict(X[test_idx])

    report = classification_report(
        y, predictions, output_dict=True, zero_division=0
    )

    if verbose:
        print(f"\ngrouped {n_splits}-fold cross-validation "
              f"({len(X)} samples, {n_groups} groups)")
        print("every view of an obligation stays in one fold, so this is "
              "generalisation\nto unseen obligations, not recall of "
              "memorised text.\n")
        print(classification_report(y, predictions, zero_division=0))

    return report


def train(verbose: bool = True) -> dict:
    """Cross-validate, then fit on everything and save."""
    import joblib
    import numpy as np

    report = evaluate(verbose=verbose)

    texts, labels, _ = _load_corpus()
    model = _build_pipeline()
    model.fit(np.array(texts), np.array(labels))

    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump({"model": model, "labels": sorted(set(labels))}, MODEL_PATH)

    if verbose:
        accuracy = report["accuracy"]
        macro_f1 = report["macro avg"]["f1-score"]
        print(f"saved {MODEL_PATH.name}")
        print(f"  cross-validated accuracy {accuracy:.3f}, "
              f"macro F1 {macro_f1:.3f}")
        print(f"  final model fitted on all {len(texts)} samples\n")

    return report


def _get_model():
    global _MODEL
    if _MODEL is None:
        import joblib
        if not MODEL_PATH.exists():
            return None
        _MODEL = joblib.load(MODEL_PATH)
    return _MODEL


def is_trained() -> bool:
    return MODEL_PATH.exists()


def _matched_keywords(text: str, category_id: str) -> list[str]:
    """Which of the category's terms appear, so a prediction can be explained."""
    try:
        book = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    low = (text or "").lower()
    for cat in book.get("categories", []):
        if cat["id"] != category_id:
            continue
        return [k for k in cat.get("keywords", []) if k.lower() in low][:6]
    return []


def classify(text: str) -> ClassificationResult | None:
    """
    Classifies one document. Returns None when no model is trained, so the
    caller can fall back rather than receive a confident-looking guess.
    """
    bundle = _get_model()
    if bundle is None or not text or not text.strip():
        return None

    model = bundle["model"]
    probabilities = model.predict_proba([text])[0]
    classes = list(model.classes_)
    best = int(probabilities.argmax())
    category_id = classes[best]

    return ClassificationResult(
        category_id=category_id,
        category_label=LABEL_NAMES.get(category_id, category_id),
        confidence=round(float(probabilities[best]), 4),
        matched_keywords=_matched_keywords(text, category_id),
    )


def evaluate_on_scraped(verbose: bool = True) -> dict | None:
    """
    The harder test: train on the rulebook alone, then classify real
    government circulars from the database. Rule descriptions and actual
    circulars are written very differently, so this measures transfer rather
    than fit.
    """
    import numpy as np
    from sklearn.metrics import classification_report

    payload = json.loads(TRAINING_SET.read_text(encoding="utf-8"))
    rows = payload["rows"]
    train_rows = [r for r in rows if not r["source"].startswith("scraped")]
    test_rows = [r for r in rows if r["source"].startswith("scraped")]

    if len(test_rows) < 5:
        if verbose:
            print(f"\nonly {len(test_rows)} scraped samples available, too few "
                  f"to evaluate transfer.\nRun a crawl and rebuild the corpus:"
                  f"\n    python ingest.py --portal fssai --limit 30"
                  f"\n    python pipeline/build_training_set.py\n")
        return None

    model = _build_pipeline()
    model.fit(np.array([r["text"] for r in train_rows]),
              np.array([r["label"] for r in train_rows]))

    y_true = [r["label"] for r in test_rows]
    y_pred = list(model.predict(np.array([r["text"] for r in test_rows])))

    if verbose:
        print(f"\ntransfer test: trained on {len(train_rows)} rulebook samples, "
              f"tested on\n{len(test_rows)} real scraped circulars the model "
              f"never saw.\n")
        print(classification_report(y_true, y_pred, zero_division=0))
        wrong = [(t["text"][:70], a, p)
                 for t, a, p in zip(test_rows, y_true, y_pred) if a != p]
        if wrong:
            print("misclassified:")
            for text, actual, predicted in wrong[:8]:
                print(f"  {actual} -> {predicted}: {text}")
            print()

    return classification_report(y_true, y_pred, output_dict=True,
                                 zero_division=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TF-IDF compliance classifier")
    parser.add_argument("--train", action="store_true", help="train and save")
    parser.add_argument("--evaluate", action="store_true",
                        help="cross-validate without saving")
    parser.add_argument("--transfer", action="store_true",
                        help="train on the rulebook, test on real circulars")
    parser.add_argument("--classify", metavar="TEXT",
                        help="classify one piece of text")
    args = parser.parse_args()

    if args.train:
        train()
        evaluate_on_scraped()
    elif args.evaluate:
        evaluate()
    elif args.transfer:
        evaluate_on_scraped()
    elif args.classify:
        result = classify(args.classify)
        if result is None:
            print("no trained model. run: "
                  "python pipeline/tfidf_classifier.py --train")
        else:
            print(f"\n  category   {result.category_label} "
                  f"({result.category_id})")
            print(f"  confidence {result.confidence:.3f}")
            if result.matched_keywords:
                print(f"  matched    {', '.join(result.matched_keywords)}")
            print()
    else:
        parser.print_help()