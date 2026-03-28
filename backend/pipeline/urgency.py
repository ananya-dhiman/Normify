"""
Urgency Scorer
--------------
Scans policy text for urgency signal phrases from rules.json
and assigns a numeric score + label.
"""
import json
from pathlib import Path

RULES_PATH = Path(__file__).parent.parent / "engine" / "rules.json"

_URGENCY_ORDER = ["critical", "high", "medium", "low"]
_URGENCY_SCORES = {"critical": 1.0, "high": 0.75, "medium": 0.5, "low": 0.25}


def _load_signals() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        return json.load(f)["urgency_signals"]


def score_urgency(text: str) -> tuple[str, float]:
    """
    Returns (urgency_label, urgency_score).
    Scans text for signal phrases; highest tier wins.
    """
    signals = _load_signals()
    normalised = text.lower()

    for level in _URGENCY_ORDER:
        phrases = signals.get(level, [])
        if any(phrase.lower() in normalised for phrase in phrases):
            return level, _URGENCY_SCORES[level]

    return "low", _URGENCY_SCORES["low"]
