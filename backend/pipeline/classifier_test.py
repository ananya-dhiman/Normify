"""
Tests for the TF-IDF compliance classifier.

Run from backend/:   python pipeline/classifier_test.py

These guard three things:

  1. The corpus builds and stays balanced enough to train on.
  2. The model classifies documents from each regulator correctly, including
     real circular titles it was not trained on.
  3. Cross-validated accuracy does not regress. The floor is set below the
     current score, not at it, so ordinary variation does not fail the build
     while a real regression still does.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline import build_training_set, tfidf_classifier  # noqa: E402

passed = 0


def check(name, fn):
    global passed
    try:
        fn()
        print(f"  ok    {name}")
        passed += 1
    except AssertionError as e:
        print(f"  FAIL  {name}\n        {e}")
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        print(f"  ERROR {name}\n        {type(e).__name__}: {e}")
        sys.exit(1)


# ------------------------------------------------------------------ corpus --
print("\ntraining corpus")


def _corpus_exists():
    assert tfidf_classifier.TRAINING_SET.exists(), (
        f"{tfidf_classifier.TRAINING_SET.name} missing. Build it:\n"
        f"        python pipeline/build_training_set.py"
    )


check("the corpus file exists", _corpus_exists)

payload = json.loads(tfidf_classifier.TRAINING_SET.read_text(encoding="utf-8"))


def _corpus_shape():
    assert len(payload["rows"]) >= 200, f"only {len(payload['rows'])} samples"
    labels = set(payload["labels"])
    assert labels == {"food_safety", "tax_compliance", "mca_filings", "other"}, \
        f"unexpected label set: {sorted(labels)}"


check("has at least 200 samples across the four labels", _corpus_shape)


def _corpus_balance():
    # No class so thin that the model cannot learn it. The merge of
    # governance and financial reporting exists precisely because an
    # unlearnable class is worse than a coarser one.
    counts = payload["counts"]
    for label in payload["labels"]:
        assert counts.get(label, 0) >= 40, \
            f"{label} has only {counts.get(label, 0)} samples"


check("no label is too thin to learn", _corpus_balance)


def _corpus_is_indian():
    # Regression guard against reintroducing the US Federal Register corpus.
    text = " ".join(r["text"] for r in payload["rows"]).lower()
    for foreign in ("federal register", "coast guard", "privacy act of 1974",
                    "superfund", "fair labor standards act"):
        assert foreign not in text, f"out-of-domain text in the corpus: {foreign}"
    for domestic in ("fssai", "gstr", "companies act", "cgst"):
        assert domestic in text, f"expected Indian regulatory term: {domestic}"


check("the corpus is Indian regulatory text, not US", _corpus_is_indian)


def _no_duplicates():
    texts = [r["text"].lower() for r in payload["rows"]]
    assert len(set(texts)) == len(texts), "duplicate samples would inflate scores"


check("no duplicate samples", _no_duplicates)


# ------------------------------------------------------------------- model --
print("\ntrained model")


def _model_exists():
    assert tfidf_classifier.is_trained(), (
        "no trained model. Train it:\n"
        "        python pipeline/tfidf_classifier.py --train"
    )


check("a trained model is on disk", _model_exists)

# Real circular titles, taken from live FSSAI, CBIC and MCA documents.
CASES = [
    ("Revision of labelling and display requirements for pre-packaged food",
     "food_safety"),
    ("Annual return in Form D1 for licensed food business operators",
     "food_safety"),
    ("Gazette Notification of Central Food Safety Officer", "food_safety"),
    ("Requirement of a trained food safety supervisor under FoSTaC",
     "food_safety"),
    ("Extension of due date for furnishing FORM GSTR-3B for August 2026",
     "tax_compliance"),
    ("Clarification on GST rate and HSN classification of branded namkeen",
     "tax_compliance"),
    ("Lowering of the aggregate turnover threshold for mandatory e-invoicing",
     "tax_compliance"),
    ("Mandatory DIR-3 KYC for directors and designated partners",
     "mca_filings"),
    ("Filing of financial statements in Form AOC-4 and annual return MGT-7",
     "mca_filings"),
    ("Half yearly return in Form MSME-1 for outstanding dues to MSME suppliers",
     "mca_filings"),
]


def _classifies_real_titles():
    wrong = []
    for text, expected in CASES:
        result = tfidf_classifier.classify(text)
        assert result is not None, "classify returned None with a model present"
        if result.category_id != expected:
            wrong.append(f"{text[:50]!r}: {expected} -> {result.category_id}")
    assert not wrong, "misclassified:\n        " + "\n        ".join(wrong)


check(f"classifies all {len(CASES)} real circular titles correctly",
      _classifies_real_titles)


def _confidence_is_sane():
    for text, _ in CASES:
        result = tfidf_classifier.classify(text)
        assert 0.0 <= result.confidence <= 1.0, \
            f"confidence out of range: {result.confidence}"
        # The US-trained DistilBERT returned around 0.29 on this domain.
        # Anything that low means the model is guessing.
        assert result.confidence >= 0.4, \
            f"confidence {result.confidence:.2f} on {text[:40]!r} is a guess"


check("confidences are in range and not guesses", _confidence_is_sane)


def _explains_itself():
    result = tfidf_classifier.classify(
        "FSSAI licence renewal and food safety audit for the food business operator"
    )
    assert result.matched_keywords, "no keywords returned to explain the call"


check("a prediction comes with the terms that support it", _explains_itself)


def _handles_junk():
    for junk in ("", "   ", "asdf"):
        result = tfidf_classifier.classify(junk)
        # Empty input returns None; short noise may classify, but must not crash.
        assert result is None or 0.0 <= result.confidence <= 1.0


check("empty and nonsense input do not crash it", _handles_junk)


# -------------------------------------------------------------- evaluation --
print("\nevaluation")


def _accuracy_floor():
    report = tfidf_classifier.evaluate(verbose=False)
    accuracy = report["accuracy"]
    macro_f1 = report["macro avg"]["f1-score"]
    # Current: 0.823 accuracy, 0.817 macro F1 under grouped CV. The floor
    # sits below that so normal variation passes and a real regression fails.
    assert accuracy >= 0.72, f"accuracy fell to {accuracy:.3f}"
    assert macro_f1 >= 0.70, f"macro F1 fell to {macro_f1:.3f}"
    print(f"        (accuracy {accuracy:.3f}, macro F1 {macro_f1:.3f})")


check("grouped cross-validation stays above the floor", _accuracy_floor)


def _every_class_is_predicted():
    # A class the model never predicts is worse than no class at all: it
    # looks like coverage that does not exist.
    report = tfidf_classifier.evaluate(verbose=False)
    for label in payload["labels"]:
        recall = report.get(label, {}).get("recall", 0)
        assert recall >= 0.5, f"{label} recall is only {recall:.2f}"


check("every label is actually predicted, none is dead weight",
      _every_class_is_predicted)


print(f"\n{passed} checks passed\n")

print("classifier on a few real titles:")
for text, _ in CASES[:5]:
    r = tfidf_classifier.classify(text)
    print(f"  {r.confidence:.2f}  {r.category_label:32} {text[:46]}")
print()