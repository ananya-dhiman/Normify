"""
Weak-labels real FSSAI/GST/MCA Act text for the obligation classifier.

Loads the extracted bare-law corpora (data/Data_Fssai.json, Data_GST.json,
Data_MCA.json), keeps only good-quality pages, splits them into sentence-level
clauses, and tags each clause "obligation" or "informational" using the
keyword heuristic in backend/engine/rules.json's obligation_signals block.
Writes backend/pipeline/obligation_training_data.json for
obligation_classifier.py to fine-tune on.

Run from the repo root:
    .venv/Scripts/python.exe scripts/weak_label_obligation.py
"""
import json
import random
import re
from collections import Counter
from pathlib import Path

_ROOT = Path(__file__).parent.parent
RULES_PATH = _ROOT / "backend" / "engine" / "rules.json"
OUT_PATH = _ROOT / "backend" / "pipeline" / "obligation_training_data.json"

DATA_FILES = [
    _ROOT / "data" / "Data_Fssai.json",
    _ROOT / "data" / "Data_GST.json",
    _ROOT / "data" / "Data_MCA.json",
]

MIN_WORDS = 8
MAX_WORDS = 100
PER_CLASS_CAP = 1500
RANDOM_SEED = 42


def _load_signals() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        return json.load(f)["obligation_signals"]


def _iter_good_pages(data: dict):
    bare_law = data["bare_law"]
    if "compendiums" in bare_law:
        for compendium in bare_law["compendiums"]:
            yield from compendium.get("pages", [])
    else:
        yield from bare_law.get("pages", [])


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _label(sentence: str, signals: dict) -> str:
    lowered = sentence.lower()
    if any(phrase in lowered for phrase in signals["definitional"]):
        return "informational"
    if any(phrase in lowered for phrase in signals["obligation"]):
        return "obligation"
    return "informational"


def build():
    signals = _load_signals()
    labeled: dict[str, list[str]] = {"obligation": [], "informational": []}

    for path in DATA_FILES:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        for page in _iter_good_pages(data):
            if page.get("quality") != "good":
                continue
            for sentence in _split_sentences(page["text"]):
                n_words = len(sentence.split())
                if not (MIN_WORDS <= n_words <= MAX_WORDS):
                    continue
                label = _label(sentence, signals)
                labeled[label].append(sentence)

    print("[weak-label] raw counts:", {k: len(v) for k, v in labeled.items()})

    rng = random.Random(RANDOM_SEED)
    for bucket in labeled.values():
        rng.shuffle(bucket)

    cap = min(PER_CLASS_CAP, *(len(v) for v in labeled.values()))
    examples = []
    for label, sentences in labeled.items():
        for sentence in sentences[:cap]:
            examples.append({"text": sentence, "label": label})
    rng.shuffle(examples)

    print(f"[weak-label] balanced cap per class: {cap}")
    print("[weak-label] final distribution:", Counter(e["label"] for e in examples))

    print("\n[weak-label] sample obligation examples:")
    for e in [e for e in examples if e["label"] == "obligation"][:5]:
        print(" -", e["text"][:140])
    print("\n[weak-label] sample informational examples:")
    for e in [e for e in examples if e["label"] == "informational"][:5]:
        print(" -", e["text"][:140])

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(examples, f, indent=2, ensure_ascii=False)
    print(f"\n[weak-label] wrote {len(examples)} examples to {OUT_PATH}")


if __name__ == "__main__":
    build()
