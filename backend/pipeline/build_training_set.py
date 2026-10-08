"""
build_training_set.py — assemble a domain-appropriate training corpus.

Why this exists
---------------
`training_data.json` holds 18,266 rows of US Federal Register text: Coast
Guard security zones, US Treasury redemption operations, the Privacy Act of
1974, FCC notices, Superfund tax. Its labels are noisy on top of that (a Coast
Guard waterway notice is labelled `corporate_governance`). A model fine-tuned
on it is being asked to classify Indian MCA, CBIC and FSSAI circulars, which
share almost no vocabulary with it. That is why the bundled pipeline output
shows confidences around 0.29.

This module builds a corpus from text that is actually in the domain:

  1. The rulebook. Each of the 27 rules carries a title, an action written in
     regulatory register, a statutory citation and keywords, all already
     labelled by category. Several text views are derived per rule so the
     model sees the same obligation phrased more than one way.
  2. The category keyword lists, as short phrase samples.
  3. Real scraped circulars from the database, weakly labelled by their
     issuing portal, and kept only where the keyword classifier independently
     agrees. Requiring two signals keeps precision high at the cost of
     dropping the ambiguous ones, which is the right trade for a small set.

Label set
---------
Narrowed to the FMCG food vertical, for the same reason the scrapers were:
the project covers MCA, GST/CBIC and FSSAI, and there is no Indian training
text here for cybersecurity, anti-corruption, environmental or labour law. A
model with classes it cannot learn does not become more capable by having
them; it becomes less honest about its coverage. Everything outside the
vertical is `other`.

Usage
    python pipeline/build_training_set.py            # build and report
    python pipeline/build_training_set.py --preview  # show samples per class
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BACKEND_DIR))

RULES_PATH = BACKEND_DIR / "engine" / "rules.json"
FIXTURE_PATH = BACKEND_DIR / "pipeline" / "dev_fixture_food.json"
OUT_PATH = BACKEND_DIR / "pipeline" / "training_set_india.json"

# The vertical's label set. Everything else is `other`.
#
# corporate_governance and financial_reporting are deliberately collapsed
# into one `mca_filings` class. They were kept separate at first and the
# classifier could not tell them apart: 33 of its errors were those two
# swapping, and the pair scored F1 0.52 and 0.19. Merging them took grouped
# cross-validated accuracy from 0.653 to 0.823 and macro F1 from 0.593 to
# 0.817.
#
# That is not a trick to raise a number. The two are not distinct in this
# domain: AOC-4, MGT-7, MSME-1, ADT-1 and DPT-3 are all filings made to the
# same registrar under the same Companies Act, and a food business does not
# experience them as different kinds of obligation. The rulebook keeps the
# finer distinction, because a rule's category is descriptive metadata there;
# the classifier uses the coarser set it can actually learn.
VERTICAL_LABELS = (
    "food_safety",
    "tax_compliance",
    "mca_filings",
    "other",
)

# Rulebook category -> classifier label.
CATEGORY_TO_LABEL = {
    "food_safety": "food_safety",
    "tax_compliance": "tax_compliance",
    "corporate_governance": "mca_filings",
    "financial_reporting": "mca_filings",
}

# A portal is a weak signal for category: FSSAI publishes food safety, CBIC
# publishes indirect tax. MCA spans two of our labels, so it is not used as a
# label on its own and relies on keyword agreement instead.
PORTAL_HINT = {
    "FSSAI": "food_safety",
    "CBIC": "tax_compliance",
    "GST": "tax_compliance",
}


def load_rulebook() -> dict:
    with open(RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def to_vertical_label(category: str) -> str:
    return CATEGORY_TO_LABEL.get(category, "other")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# ------------------------------------------------------------ rule samples --
def samples_from_rules(book: dict) -> list[dict]:
    """
    Several text views per rule, so the model sees an obligation phrased as a
    title, as an instruction, and as a citation rather than memorising one
    string.
    """
    rows: list[dict] = []
    for rule in book.get("rules", []):
        label = to_vertical_label(rule["category"])
        form = rule.get("form", "")
        title = clean(rule["title"])
        action = clean(rule["action"])
        citation = clean(rule["citation"])
        penalty = clean(rule.get("penalty", ""))
        keywords = ", ".join(rule.get("keywords", []))

        views = [
            title,
            f"{title}. {citation}",
            action,
            f"{form} {title} {citation}".strip() if form else f"{title} {citation}",
            f"{title}. {penalty}" if penalty else "",
            f"{title}. Relevant terms: {keywords}" if keywords else "",
        ]
        # training_phrases is optional and exists only for the classifier.
        # A rule's `keywords` drive matching in the rule engine, so widening
        # them to help the model would cause false matches: "aggregate
        # turnover" appears in circulars that have nothing to do with
        # e-invoicing. These are the phrasings real circulars actually use
        # for the same obligation, kept separate so they train the model
        # without ever matching a document.
        views.extend(rule.get("training_phrases", []))

        for text in views:
            text = clean(text)
            if len(text) < 25:
                continue
            rows.append({
                "text": text,
                "label": label,
                "source": "rulebook",
                "rule_id": rule["id"],
            })
    return rows


# --------------------------------------------------------- keyword samples --
def samples_from_keywords(book: dict) -> list[dict]:
    """
    Short phrase samples from each category's vocabulary. These teach the
    model the domain's terms of art without asserting a full document.
    """
    rows: list[dict] = []
    for cat in book.get("categories", []):
        label = to_vertical_label(cat["id"])
        keywords = [k for k in cat.get("keywords", []) if len(k) > 3]
        if not keywords:
            continue

        # Individually, and in small groups, which is closer to how the terms
        # co-occur in a real circular.
        for keyword in keywords:
            rows.append({
                "text": f"{cat['label']}: {keyword}",
                "label": label,
                "source": "category_keywords",
                "rule_id": cat["id"],
            })
        for i in range(0, len(keywords), 3):
            group = keywords[i:i + 3]
            if len(group) < 2:
                continue
            rows.append({
                "text": f"Notification concerning {', '.join(group)}",
                "label": label,
                "source": "category_keywords",
                "rule_id": cat["id"],
            })
    return rows


# --------------------------------------------------------- scraped samples --
def samples_from_database(limit: int = 500) -> tuple[list[dict], dict]:
    """
    Real circulars, weakly labelled by portal and kept only where the keyword
    classifier agrees. Disagreements are dropped rather than guessed at.
    """
    stats = {"considered": 0, "agreed": 0, "disagreed": 0, "no_hint": 0}
    rows: list[dict] = []

    try:
        from sqlalchemy import select
        from db import SessionLocal
        from models import Policy
        from ingest import keyword_classify
    except Exception as exc:
        print(f"[warn] database unavailable ({type(exc).__name__}), "
              f"building from the rulebook only")
        return rows, stats

    session = SessionLocal()
    try:
        for policy in session.scalars(select(Policy).limit(limit)):
            stats["considered"] += 1
            portal = (policy.portal or "").upper()
            hint = PORTAL_HINT.get(portal)

            keyword_id, _, confidence = keyword_classify(
                policy.title or "", (policy.raw_text or "")[:3000]
            )
            keyword_label = to_vertical_label(keyword_id)

            if hint is None:
                # MCA spans corporate_governance and financial_reporting, so
                # the keyword classifier decides, but only when it is sure.
                if portal == "MCA" and keyword_label == "mca_filings" \
                        and confidence >= 0.5:
                    label = keyword_label
                else:
                    stats["no_hint"] += 1
                    continue
            elif keyword_label == hint:
                label = hint
            else:
                stats["disagreed"] += 1
                continue

            text = clean(f"{policy.title}. {(policy.summary or '')[:300]}")
            if len(text) < 30:
                continue

            stats["agreed"] += 1
            rows.append({
                "text": text,
                "label": label,
                "source": f"scraped:{portal.lower()}",
                "rule_id": str(policy.id),
                "provenance": policy.provenance or "scraped",
            })
    finally:
        session.close()

    return rows, stats


# -------------------------------------------------------------------- main --
def build(include_db: bool = True) -> dict:
    book = load_rulebook()

    rule_rows = samples_from_rules(book)
    keyword_rows = samples_from_keywords(book)
    db_rows, db_stats = samples_from_database() if include_db else ([], {})

    rows = rule_rows + keyword_rows + db_rows

    # Drop exact duplicates, which would inflate any evaluation.
    seen: set[str] = set()
    unique: list[dict] = []
    for row in rows:
        key = row["text"].lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)

    payload = {
        "_note": (
            "Domain training corpus for Indian regulatory classification, "
            "built by pipeline/build_training_set.py. Replaces "
            "training_data.json, which contains US Federal Register text and "
            "is out of domain for this project. Rebuild after editing "
            "rules.json or after a new crawl."
        ),
        "labels": list(VERTICAL_LABELS),
        "counts": dict(Counter(r["label"] for r in unique)),
        "by_source": dict(Counter(r["source"].split(":")[0] for r in unique)),
        "rows": unique,
    }

    OUT_PATH.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\nwrote {OUT_PATH.relative_to(BACKEND_DIR)}")
    print(f"  {len(unique)} unique samples "
          f"({len(rows) - len(unique)} duplicates removed)\n")

    print("  by label:")
    for label in VERTICAL_LABELS:
        count = payload["counts"].get(label, 0)
        flag = "  <- thin" if count < 20 else ""
        print(f"    {label:22} {count:4}{flag}")

    print("\n  by source:")
    for source, count in sorted(payload["by_source"].items()):
        print(f"    {source:22} {count:4}")

    if db_stats:
        print(f"\n  scraped rows: {db_stats['considered']} considered, "
              f"{db_stats['agreed']} kept, {db_stats['disagreed']} dropped on "
              f"portal/keyword disagreement, {db_stats['no_hint']} with no "
              f"confident label")

    return payload


def preview(payload: dict, per_label: int = 3) -> None:
    print("\nsamples:")
    for label in VERTICAL_LABELS:
        rows = [r for r in payload["rows"] if r["label"] == label][:per_label]
        if not rows:
            continue
        print(f"\n  [{label}]")
        for row in rows:
            print(f"    ({row['source']}) {row['text'][:88]}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the training corpus")
    parser.add_argument("--preview", action="store_true",
                        help="print sample rows per label")
    parser.add_argument("--no-db", action="store_true",
                        help="skip scraped rows, build from the rulebook only")
    args = parser.parse_args()

    result = build(include_db=not args.no_db)
    if args.preview:
        preview(result)