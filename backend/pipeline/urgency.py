"""
Urgency Scorer
--------------
Assigns an urgency label and score to a circular from the signal vocabulary
in rules.json.

Scoring rather than first-match. The earlier version returned the highest tier
that had any single phrase hit, which produced two failure modes on real
documents: a circular carrying one incidental strong word outranked one that
was substantively urgent, and a genuinely urgent notice scored `low` whenever
its wording missed the narrow phrase list. Both were visible on the fixture
set, where a GSTR-3B due-date extension came out `low`.

The current approach accumulates weighted evidence across tiers and lets the
balance decide, with two structural overrides that reflect how Indian
regulators write:

  - A document that states an obligation *and* a consequence for missing it
    ("shall furnish by ... penalty of one hundred rupees for each day") is at
    least high, regardless of the rest of its wording.

  - A document that disclaims obligation ("consultation paper", "does not
    impose any obligation") is capped at low even when it quotes the statute
    it proposes to amend, which such papers invariably do.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

RULES_PATH = Path(__file__).parent.parent / "engine" / "rules.json"

TIER_SCORES = {"critical": 1.0, "high": 0.75, "medium": 0.5, "low": 0.25}
TIER_WEIGHTS = {"critical": 4.0, "high": 2.0, "medium": 0.75, "low": -1.5}

# Phrases that state a consequence for non-compliance.
_CONSEQUENCE = re.compile(
    r"penalt|late fee|additional fee|fine of|interest (at|under)|"
    r"prosecut|imprison|shall be cancelled|shall be suspended|"
    r"deactivat|shall not be entitled|misbranded|per day|each day",
    re.I,
)
# Phrases that state a dated obligation.
_OBLIGATION = re.compile(
    r"not later than|last date|due date|on or before|shall (file|furnish|"
    r"be furnished|submit)|mandatory|with effect from|within (\w+|\d+) (days|months)",
    re.I,
)
# Phrases that disclaim any present obligation.
_NON_BINDING = re.compile(
    r"consultation paper|discussion paper|invites comments|comments may be "
    r"submitted|does not impose any obligation|does not create a new obligation|"
    r"draft amendment|proposed amendment",
    re.I,
)


@lru_cache(maxsize=1)
def _load_signals() -> dict:
    with open(RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)["urgency_signals"]


def score_urgency_detail(text: str) -> dict:
    """Full scoring breakdown. Useful for the model-stats demo and for viva."""
    signals = _load_signals()
    body = (text or "").lower()

    hits = {}
    total = 0.0
    for tier, phrases in signals.items():
        matched = [p for p in phrases if p.lower() in body]
        if matched:
            hits[tier] = matched
        # Diminishing returns: three hits in a tier is not three times the
        # evidence of one, it is the same finding restated.
        if matched:
            total += TIER_WEIGHTS.get(tier, 0.0) * (1 + 0.25 * (len(matched) - 1))

    has_consequence = bool(_CONSEQUENCE.search(body))
    has_obligation = bool(_OBLIGATION.search(body))
    non_binding = bool(_NON_BINDING.search(body))

    if non_binding and not has_consequence:
        label = "low"
        reason = "non-binding: consultation or draft with no stated consequence"
    elif "critical" in hits:
        label = "critical"
        reason = f"critical signal: {hits['critical'][0]}"
    elif has_obligation and has_consequence:
        label = "high"
        reason = "states a dated obligation and a consequence for missing it"
    elif total >= 2.0:
        label = "high"
        reason = "accumulated high-tier signals"
    elif total >= 0.75 or has_obligation:
        label = "medium"
        reason = "advisory or procedural language"
    else:
        label = "low"
        reason = "no obligation or consequence language found"

    return {
        "urgency": label,
        "score": TIER_SCORES[label],
        "raw_score": round(total, 2),
        "reason": reason,
        "matched": hits,
        "has_obligation": has_obligation,
        "has_consequence": has_consequence,
        "non_binding": non_binding,
    }


def score_urgency(text: str) -> tuple[str, float]:
    """Returns (urgency_label, urgency_score). Stable public signature."""
    detail = score_urgency_detail(text)
    return detail["urgency"], detail["score"]
