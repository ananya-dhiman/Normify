"""
NLP Policy Classifier
---------------------
Classifies a regulatory policy text into a category from rules.json
using keyword-frequency scoring. No external model required.
"""
import json
import re
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

RULES_PATH = Path(__file__).parent.parent / "engine" / "rules.json"


@dataclass
class ClassificationResult:
    category_id: str
    category_label: str
    confidence: float          # 0.0 – 1.0
    matched_keywords: list[str]


def _load_rules() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        return json.load(f)


def _tokenize(text: str) -> str:
    return text.lower()


def classify(text: str) -> Optional[ClassificationResult]:
    """
    Return the best-matching category for the given policy text.
    Returns None if no keywords match at all.
    """
    rules = _load_rules()
    normalised = _tokenize(text)

    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}

    for cat in rules["categories"]:
        hits = [kw for kw in cat["keywords"] if kw.lower() in normalised]
        if hits:
            scores[cat["id"]] = len(hits) / len(cat["keywords"])
            matched[cat["id"]] = hits

    if not scores:
        return None

    best_id = max(scores, key=lambda k: scores[k])
    best_cat = next(c for c in rules["categories"] if c["id"] == best_id)

    return ClassificationResult(
        category_id=best_id,
        category_label=best_cat["label"],
        confidence=round(scores[best_id], 4),
        matched_keywords=matched[best_id],
    )
