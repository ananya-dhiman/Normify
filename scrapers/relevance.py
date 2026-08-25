"""
relevance.py — Filter 1: is this a regulatory item at all?

Not "does this apply to my startup" (that's per-company applicability,
built later against a company profile) — this is upstream of that: does
the document represent food-safety/tax regulation in the first place, or
is it FSSAI/GST conducting their own internal business (hiring,
procurement, press releases)? That answer is the same for every user, so
it's decided once, centrally, before anything else touches the record.

Rule-based on title text, because the source pages carry no stable
category tag to select on (see fssai_scraper.py's docstring). Built and
checked against the real titles in data/*.json — see check_relevance.py
to audit it against new data as the corpus grows.

Deliberately conservative: only patterns that are unambiguous noise are
matched. Anything not matched defaults to "regulatory" — a missed rule
change is worse than reviewing one extra irrelevant item, so this errs
toward over-inclusion rather than under-inclusion.

Every verdict carries which rule fired, so a wrong call is auditable and
correctable rather than a silent drop — nothing is deleted, only tagged.
"""

import re
from dataclasses import dataclass

# ── Noise categories ──────────────────────────────────────────────────────────
# Each is (category_name, compiled_pattern). First match wins; order matters
# only where categories could otherwise overlap (none currently do).

_RULES: list[tuple[str, re.Pattern]] = [
    ("procurement", re.compile(
        r"\bGeM\s*bid\b|\bGEM/20\d\d/|\btender\b|\be-?tender\b|"
        r"\bexpression of interest\b|\bEOI\b",
        re.IGNORECASE,
    )),
    ("recruitment", re.compile(
        r"\bvacanc(y|ies)\b|\brecruitment\b|\bselect(ion)? list\b|"
        r"\bwalk-?in interview\b|\bempanelment\b|\bhiring\b",
        re.IGNORECASE,
    )),
    ("press", re.compile(
        r"\bstrengthens\b|\bdeepens\b|\bstakeholder engagement\b|"
        r"\bcracks? down\b|\bcelebrat|\binaugurat|\bcommemorat|"
        r"\bconducts? .*\bworkshop\b|"
        r"\brevenue collections? for the month\b|\bmonthly (bulletin|report)\b",
        re.IGNORECASE,
    )),
    ("internal_admin", re.compile(
        r"\bappointment of designated officer\b|\bdesignated officer for\b",
        re.IGNORECASE,
    )),
    ("training_promo", re.compile(
        r"\bexecutive diploma\b|\bcertificate course\b|"
        r"\btraining program(me)?\b|\bcapacity building\b",
        re.IGNORECASE,
    )),
]

REGULATORY = "regulatory"  # the default bucket — no rule matched


@dataclass
class RelevanceResult:
    content_type: str   # regulatory | procurement | recruitment | press | internal_admin | training_promo
    is_noise: bool
    matched_rule: str = ""  # the regex that fired, for auditing


def classify(title: str) -> RelevanceResult:
    """Classify a document title as regulatory content or internal noise."""
    title = title or ""
    for category, pattern in _RULES:
        match = pattern.search(title)
        if match:
            return RelevanceResult(category, True, match.group(0))
    return RelevanceResult(REGULATORY, False)
