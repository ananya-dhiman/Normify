"""
ingest.py — the missing link between the scrapers and the API.

Before this existed the project had three working parts that never spoke to
each other: scrapers that returned objects nobody consumed, an NLP pipeline
that read a JSON fixture, and an API that served a hardcoded empty list. This
module is the single path from a government portal to a row the frontend can
fetch.

    scrape -> identify (dedupe) -> classify -> score urgency -> summarise -> persist

Usage
    python ingest.py --seed                      load the bundled fixture
    python ingest.py --portal fssai --limit 10   scrape one portal for real
    python ingest.py --portal all --limit 5      scrape the active registry
    python ingest.py --stats                     what is currently in the DB

Document identity uses a timestamp and publication-date signature rather than
a hash of the full payload, per the Activity 7 revision: the signature is
built from the portal, the normalised title and the publication date, so an
unchanged PDF is recognised without downloading and hashing it again. A
content hash is still computed when a document carries no usable date, since
a title alone is not a reliable identity.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402

from db import SessionLocal, init_db  # noqa: E402
from models import Category, Policy, UrgencyLevel  # noqa: E402

RULES_PATH = BACKEND_DIR / "engine" / "rules.json"
FIXTURE_PATH = BACKEND_DIR / "pipeline" / "pipeline_output.json"
FOOD_FIXTURE_PATH = BACKEND_DIR / "pipeline" / "dev_fixture_food.json"

# Portals kept in scope after the Activity 7 narrowing to the FMCG food
# vertical. The archived scrapers still exist but are not ingested.
ACTIVE_PORTALS = ("mca", "gst", "cbic", "fssai")


# --------------------------------------------------------------- identity ---
def normalise(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def doc_signature(portal: str, title: str, published: str | None) -> str:
    """
    Timestamp-based identity. Cheap to compute, stable across re-crawls, and
    does not require fetching the document body.
    """
    date_part = (published or "undated")[:10]
    return f"{(portal or '?').upper()}::{date_part}::{normalise(title)[:180]}"


def content_hash(text: str) -> str | None:
    if not text or len(text.strip()) < 50:
        return None
    return hashlib.sha256(normalise(text).encode("utf-8")).hexdigest()


# ----------------------------------------------------------------- parsing ---
def parse_date(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    formats = (
        "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
        "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y",
        "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
    )
    for fmt in formats:
        try:
            return datetime.strptime(text[:len(fmt) + 6].strip(), fmt)
        except ValueError:
            continue
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        try:
            return datetime(*map(int, match.groups()))
        except ValueError:
            pass
    return None


def coerce_urgency(value) -> UrgencyLevel:
    try:
        return UrgencyLevel(str(value).lower())
    except ValueError:
        return UrgencyLevel.LOW


# ---------------------------------------------------------------- pipeline ---
def load_pipeline():
    """
    Imports the NLP stages lazily. Transformers and torch are heavy and are
    not needed for --seed or --stats, so importing at call time keeps those
    paths fast and lets the module work on a machine without the models.
    """
    stages = {"classify": None, "urgency": None, "summarise": None, "obligation": None}

    try:
        from pipeline.urgency import score_urgency
        stages["urgency"] = score_urgency
    except Exception as exc:
        print(f"[warn] urgency scorer unavailable: {exc}")

    # Classifier selection, best available first.
    #
    #   1. TF-IDF trained on Indian regulatory text (the Evaluation 1
    #      baseline). Cheap, and it is the only one trained in-domain.
    #   2. DistilBERT, but only if a model is already on disk. Fine-tuned on
    #      the same Indian corpus as option 1, so the two are comparable;
    #      TF-IDF stays first because it is cheaper.
    #   3. Rulebook keywords, which always work.
    #
    # A classifier is never trained as a side effect of loading data.
    # bert_classifier.classify() calls train() itself when no model exists,
    # and ingestion calls classify() once per document, so seeding 12
    # documents once kicked off twelve separate 3-epoch training runs over
    # 18,000 rows, each abandoned when the next document arrived. Training is
    # opt-in via --train-classifier.
    try:
        from pipeline import tfidf_classifier
        if tfidf_classifier.is_trained():
            stages["classify"] = tfidf_classifier.classify
            print("[classifier] TF-IDF, trained on Indian regulatory text")
    except Exception as exc:
        print(f"[warn] TF-IDF classifier unavailable ({type(exc).__name__})")

    if stages["classify"] is None:
        try:
            from pipeline.bert_classifier import MODEL_DIR
            if MODEL_DIR.exists():
                from pipeline.bert_classifier import classify
                stages["classify"] = classify
                print(f"[classifier] DistilBERT at {MODEL_DIR}")
        except Exception as exc:
            print(f"[warn] DistilBERT unavailable ({type(exc).__name__})")

    if stages["classify"] is None:
        print("[classifier] none trained, using rulebook keywords")
        print("             to train the TF-IDF baseline (about 10 seconds):")
        print("               python pipeline/build_training_set.py")
        print("               python pipeline/tfidf_classifier.py --train")

    # Obligation vs informational, a second DistilBERT. Same rule as above:
    # only if already trained, because its classify() trains on a miss.
    try:
        from pipeline.obligation_classifier import MODEL_DIR as OBL_DIR
        if OBL_DIR.exists():
            from pipeline.obligation_classifier import classify as obligation_classify
            stages["obligation"] = obligation_classify
            print(f"[obligation] DistilBERT at {OBL_DIR}")
        else:
            print("[obligation] no model, run: python pipeline/obligation_classifier.py")
    except Exception as exc:
        print(f"[warn] obligation classifier unavailable ({type(exc).__name__})")

    try:
        from pipeline.summariser import summarise
        stages["summarise"] = summarise
    except Exception as exc:
        print(f"[warn] summariser unavailable ({type(exc).__name__}), "
              f"using extractive fallback")

    return stages


def train_classifier(deep: bool = False) -> None:
    """
    Trains a classifier and saves it. A deliberate separate command, never a
    side effect of loading data.

    Defaults to the TF-IDF baseline, which trains in about ten seconds on
    Indian regulatory text. --deep fine-tunes DistilBERT on the same corpus,
    which takes a few minutes on CPU.
    """
    if not deep:
        try:
            from pipeline import build_training_set, tfidf_classifier
        except Exception as exc:
            print(f"[error] cannot train: {type(exc).__name__}: {exc}")
            print("        this needs scikit-learn and joblib")
            return

        print("[classifier] building the training corpus")
        build_training_set.build(include_db=True)
        print("[classifier] training TF-IDF + logistic regression")
        tfidf_classifier.train()
        tfidf_classifier.evaluate_on_scraped()
        print("  now run: python ingest.py --seed --reclassify\n")
        return

    try:
        from pipeline.bert_classifier import MODEL_DIR, train
    except Exception as exc:
        print(f"[error] cannot train DistilBERT: {type(exc).__name__}: {exc}")
        print("        this needs torch and transformers "
              "(pip install -r requirements.txt)")
        return

    if MODEL_DIR.exists():
        print(f"[classifier] a trained model already exists at {MODEL_DIR}")
        print("             delete that folder first to retrain from scratch")
        return

    print("[classifier] training DistilBERT on training_set_india.json. "
          "A few minutes on CPU.\n")
    try:
        train(verbose=True)
    except KeyboardInterrupt:
        print("\n[classifier] interrupted. No model was saved.")
        return
    except Exception as exc:
        print(f"\n[error] training failed: {type(exc).__name__}: {exc}")
        return

    if MODEL_DIR.exists():
        print(f"\n[classifier] saved to {MODEL_DIR}")
    else:
        print("\n[warn] training finished but no model directory was written")


def keyword_classify(title: str, body: str) -> tuple[str, str, float]:
    """
    Rulebook-keyword classifier, used when the transformer model is not
    available. Also a useful sanity check on the trained model: if this
    disagrees wildly, one of the two is wrong.
    """
    with open(RULES_PATH, encoding="utf-8") as fh:
        book = json.load(fh)
    haystack = normalise(f"{title} {body[:2000]}")
    best, best_hits = None, 0
    for cat in book.get("categories", []):
        hits = sum(1 for kw in cat.get("keywords", []) if normalise(kw) in haystack)
        if hits > best_hits:
            best, best_hits = cat, hits
    if not best:
        return "unclassified", "General / Unclassified", 0.0
    return best["id"], best["label"], min(1.0, best_hits / 4)


def keyword_urgency(text: str) -> tuple[str, float]:
    with open(RULES_PATH, encoding="utf-8") as fh:
        signals = json.load(fh).get("urgency_signals", {})
    low = (text or "").lower()
    for level, weight in (("critical", 1.0), ("high", 0.75), ("medium", 0.5), ("low", 0.25)):
        for phrase in signals.get(level, []):
            if phrase.lower() in low:
                return level, weight
    return "low", 0.2


def process(record: dict, stages: dict) -> dict:
    """Runs one raw record through classification, urgency and summarisation."""
    title = record.get("title", "")
    body = record.get("raw_text") or record.get("content") or ""

    # -- classification
    category_id = record.get("category_id")
    category = record.get("category")
    confidence = record.get("confidence")
    if not category_id:
        # Title first, then body. The title is the single most informative
        # field in a government circular: it names the instrument, the
        # regulator and the subject in one line, and it is the only text
        # that is always present. Classifying on the body alone meant that
        # every row crawled while PDF extraction was failing fell through
        # to the keyword classifier, which read "Gazette Notification" as
        # corporate governance and filed FSSAI food-safety notifications
        # under MCA.
        classify_text = f"{title}. {body}".strip(". ") if title else body
        if stages["classify"] and classify_text:
            try:
                result = stages["classify"](classify_text)
                category_id = result.category_id
                category = result.category_label
                confidence = result.confidence
            except Exception:
                category_id = None
        if not category_id:
            category_id, category, confidence = keyword_classify(title, body)

    # -- urgency
    urgency = record.get("urgency")
    urgency_score = record.get("urgency_score")
    if not urgency:
        source_text = f"{title} {body}"
        if stages["urgency"]:
            try:
                urgency, urgency_score = stages["urgency"](source_text)
            except Exception:
                urgency = None
        if not urgency:
            urgency, urgency_score = keyword_urgency(source_text)

    # -- summary
    summary = record.get("summary")
    if not summary and body and stages["summarise"]:
        try:
            summary = stages["summarise"](body, use_llm=False, max_tokens=150)
        except Exception:
            summary = None
    if not summary and body:
        # Was clean[:400]. On a Gazette of India PDF the first 400 characters
        # are the masthead, so every gazette circular in the database ended
        # up summarised as the printer's registry number. extractive.py has
        # no heavy dependencies, so unlike the transformer summariser it is
        # always importable and this fallback is always the good one.
        try:
            from pipeline.extractive import extractive_summary
            summary = extractive_summary(body) or None
        except Exception:
            clean = re.sub(r"\s+", " ", body).strip()
            summary = (clean[:400] + "...") if len(clean) > 400 else (clean or None)

    # -- obligation
    obligation = obligation_confidence = None
    if stages.get("obligation"):
        try:
            result = stages["obligation"](f"{title}. {body}".strip(". "))
            obligation, obligation_confidence = result.label, result.confidence
        except Exception:
            pass

    published = parse_date(record.get("published_at") or record.get("date_str"))

    return {
        "title": title[:512],
        "source_url": (record.get("url") or record.get("source_url") or "")[:1024] or None,
        "portal": (record.get("portal") or record.get("source") or "").upper()[:128] or None,
        "category": category,
        "category_id": category_id,
        "confidence": confidence,
        "matched_keywords": record.get("matched_keywords") or [],
        "summary": summary,
        "urgency": coerce_urgency(urgency),
        "urgency_score": float(urgency_score or 0.0),
        "obligation": obligation,
        "obligation_confidence": obligation_confidence,
        "raw_text": body[:200000] or None,
        "published_at": published,
        "scraped_at": parse_date(record.get("scraped_at")) or datetime.now(timezone.utc),
    }


# ----------------------------------------------------------------- persist ---
def persist(records: list[dict], stages: dict, reclassify: bool = False) -> dict:
    added = skipped = updated = 0
    session = SessionLocal()
    try:
        for record in records:
            processed = process(record, stages)
            if not processed["title"]:
                skipped += 1
                continue

            sig = doc_signature(
                processed["portal"],
                processed["title"],
                processed["published_at"].isoformat() if processed["published_at"] else None,
            )
            chash = content_hash(processed["raw_text"] or "")

            existing = session.scalar(select(Policy).where(Policy.doc_signature == sig))
            if existing is None and chash:
                existing = session.scalar(select(Policy).where(Policy.content_hash == chash))

            if existing is not None:
                # Backfill fields a previous shallow crawl may have missed
                # without touching the identity of the row. With --reclassify,
                # also refresh the derived NLP fields: editing the category
                # keywords or urgency signals otherwise has no effect on rows
                # already in the database, which silently hides the change.
                changed = False
                backfill = ("summary", "raw_text", "source_url", "category", "category_id")
                derived = ("category", "category_id", "confidence", "urgency", "urgency_score",
                           "obligation", "obligation_confidence")
                for field in backfill:
                    if not getattr(existing, field) and processed.get(field):
                        setattr(existing, field, processed[field])
                        changed = True

                # Backfilling only empty fields is the right rule for a
                # shallow crawl, which must never overwrite good data with
                # worse. It stops being right the moment extraction improves:
                # rows ingested while every PDF came back empty hold a
                # title-only summary, which is not missing, so it was never
                # replaced. Substantially more document text is the one
                # signal that this crawl genuinely knows more than the
                # stored row, so it is the only case that overwrites.
                incoming = processed.get("raw_text") or ""
                stored = existing.raw_text or ""
                if len(incoming) > max(len(stored) * 2, 500):
                    existing.raw_text = incoming
                    if processed.get("summary"):
                        existing.summary = processed["summary"]
                    changed = True
                if reclassify:
                    for field in derived:
                        if processed.get(field) is not None:
                            setattr(existing, field, processed[field])
                    changed = True
                if changed:
                    updated += 1
                else:
                    skipped += 1
                continue

            session.add(Policy(
                **processed,
                doc_signature=sig,
                content_hash=chash,
                provenance=record.get("_provenance", "scraped"),
            ))
            added += 1

        session.commit()
    finally:
        session.close()
    return {"added": added, "updated": updated, "skipped": skipped}


def sync_categories() -> int:
    with open(RULES_PATH, encoding="utf-8") as fh:
        book = json.load(fh)
    session = SessionLocal()
    try:
        for cat in book.get("categories", []):
            row = session.get(Category, cat["id"])
            if row is None:
                session.add(Category(id=cat["id"], label=cat["label"],
                                     keywords=cat.get("keywords", [])))
            else:
                row.label = cat["label"]
                row.keywords = cat.get("keywords", [])
        session.commit()
        return len(book.get("categories", []))
    finally:
        session.close()


# ------------------------------------------------------------------ sources ---
def load_food_fixture() -> list[dict]:
    """
    Representative MCA, CBIC and FSSAI circulars for the food vertical, so the
    rule engine and UI can be exercised with no network access. Marked
    provenance="fixture" so the UI badges these as sample data; they are never
    presented as scraped documents.
    """
    if not FOOD_FIXTURE_PATH.exists():
        print(f"[error] food fixture not found at {FOOD_FIXTURE_PATH}")
        return []
    with open(FOOD_FIXTURE_PATH, encoding="utf-8") as fh:
        payload = json.load(fh)
    records = payload.get("records", [])
    for r in records:
        r["_provenance"] = "fixture"
    return records


def load_fixture() -> list[dict]:
    """The legacy generic pipeline output, retained for pipeline regression."""
    if not FIXTURE_PATH.exists():
        print(f"[error] fixture not found at {FIXTURE_PATH}")
        return []
    with open(FIXTURE_PATH, encoding="utf-8") as fh:
        records = json.load(fh)

    # The fixture carries no body text; pull it from the matching dummy input
    # so summaries and keyword matching have something to work with.
    dummy_path = BACKEND_DIR / "pipeline" / "dummy_policies.json"
    bodies = {}
    if dummy_path.exists():
        with open(dummy_path, encoding="utf-8") as fh:
            bodies = {d["id"]: d.get("raw_text", "") for d in json.load(fh)}
    for r in records:
        r.setdefault("raw_text", bodies.get(r.get("id"), ""))
    return records


def scrape_portal(name: str, limit: int, raise_errors: bool = False) -> list[dict]:
    from scrapers import SCRAPER_REGISTRY, UNAVAILABLE_SCRAPERS

    key = name.lower()
    if key in UNAVAILABLE_SCRAPERS:
        print(f"[error] scraper '{key}' could not be loaded: "
              f"{UNAVAILABLE_SCRAPERS[key]}")
        print(f"        install its dependencies (see requirements.txt) "
              f"and try again")
        return []
    if key not in SCRAPER_REGISTRY:
        print(f"[error] unknown portal '{key}'. Available: {sorted(SCRAPER_REGISTRY)}")
        return []

    print(f"[scrape] {key} ...")
    scraper_class = SCRAPER_REGISTRY[key]
    try:
        # Pass the limit down where the scraper supports it, so it can stop
        # before doing expensive per-document work. Scrapers that predate
        # that parameter are constructed the old way.
        try:
            scraper = scraper_class(max_items=limit)
        except TypeError:
            scraper = scraper_class()
        updates = scraper.scrape()
    except Exception as exc:
        print(f"[error] {key} scraper failed: {type(exc).__name__}: {exc}")
        # The CLI prints and carries on so one broken portal does not abort a
        # --portal all run. The scheduler needs the exception itself, because
        # "the scraper crashed" and "the site returned nothing" are different
        # problems and recording both as empty hides the first.
        if raise_errors:
            raise
        return []

    records = []
    for u in updates[:limit]:
        records.append({
            "title": getattr(u, "title", ""),
            "url": getattr(u, "url", ""),
            "portal": getattr(u, "source", key.upper()),
            "raw_text": getattr(u, "raw_text", ""),
            "scraped_at": getattr(u, "scraped_at", None),
            "published_at": getattr(u, "date_str", None),
        })
    print(f"[scrape] {key}: {len(records)} records")
    return records


def show_stats() -> None:
    session = SessionLocal()
    try:
        total = session.scalar(select(func.count()).select_from(Policy)) or 0
        print(f"\npolicies in database: {total}")
        if total:
            print("\nby portal:")
            for portal, count in session.execute(
                select(Policy.portal, func.count()).group_by(Policy.portal)
                .order_by(func.count().desc())
            ):
                print(f"  {str(portal or '(none)'):<12} {count}")
            print("\nby urgency:")
            for urgency, count in session.execute(
                select(Policy.urgency, func.count()).group_by(Policy.urgency)
            ):
                label = urgency.value if hasattr(urgency, "value") else urgency
                print(f"  {str(label):<12} {count}")
            print("\nmost recent:")
            # Ordered by publication date, not scrape time. A single crawl
            # stamps every row with the same scraped_at, so sorting by it
            # returns an arbitrary five and labels them "most recent", which
            # showed March entries at the top of a September crawl.
            for p in session.scalars(
                select(Policy)
                .order_by(Policy.published_at.desc().nullslast(),
                          Policy.scraped_at.desc())
                .limit(5)
            ):
                date = p.published_at.date() if p.published_at else "undated"
                prov = "" if (p.provenance or "scraped") == "scraped" else "  [sample]"
                print(f"  [{p.portal}] {date}  {p.title[:60]}{prov}")
        cats = session.scalar(select(func.count()).select_from(Category)) or 0
        print(f"\ncategories: {cats}\n")
    finally:
        session.close()


def reclassify_all() -> dict:
    """
    Re-derives category, confidence and urgency for every row already in the
    database, from the title and document text it already holds.

    --reclassify only reaches rows that appear in the batch being ingested,
    so `--seed --reclassify` refreshes the twelve fixtures and nothing else.
    Scraped rows keep whatever label they were given on the day they were
    first seen, which means retraining the classifier or editing rules.json
    changes nothing a user can see. This is the command that applies those
    changes to what is already stored.

    No network, no scraping. It reads each row and rewrites only the derived
    fields, so identity, provenance and dates are untouched.
    """
    stages = load_pipeline()
    session = SessionLocal()
    changed = unchanged = resummarised = 0
    moves: list[tuple[str, str, str]] = []

    try:
        rows = list(session.scalars(select(Policy)))
        print(f"[reclassify] {len(rows)} rows in the database")

        for row in rows:
            before = row.category_id
            processed = process(
                {
                    "title": row.title or "",
                    "raw_text": row.raw_text or "",
                    "portal": row.portal,
                    "source_url": row.source_url,
                    "published_at": row.published_at,
                },
                stages,
            )

            for field in ("category", "category_id", "confidence",
                          "urgency", "urgency_score",
                          "obligation", "obligation_confidence"):
                if processed.get(field) is not None:
                    setattr(row, field, processed[field])
            if processed.get("matched_keywords"):
                row.matched_keywords = processed["matched_keywords"]

            # Summaries are derived too, so re-deriving them is the point of
            # this command. It is what repairs rows whose summary is a
            # gazette masthead, written when the summariser could not be
            # imported and the fallback took the first 400 characters.
            if processed.get("summary") and processed["summary"] != row.summary:
                row.summary = processed["summary"]
                resummarised += 1

            if row.category_id != before:
                changed += 1
                moves.append(((row.title or "")[:52], before or "none",
                              row.category_id or "none"))
            else:
                unchanged += 1

        session.commit()
    finally:
        session.close()

    print(f"\n[reclassify] {changed} changed, {unchanged} unchanged, "
          f"{resummarised} summaries rewritten")
    if moves:
        print("\nmoved:")
        for title, old, new in moves[:25]:
            print(f"  {old:>22} -> {new:<22} {title}")
        if len(moves) > 25:
            print(f"  ... and {len(moves) - 25} more")
    print()
    return {"changed": changed, "unchanged": unchanged}


def main() -> None:
    parser = argparse.ArgumentParser(description="Normify ingestion pipeline")
    parser.add_argument("--reclassify-all", action="store_true",
                        help="re-derive category and urgency for every row "
                             "already in the database, then exit. Use after "
                             "retraining the classifier or editing rules.json")
    parser.add_argument("--seed", action="store_true",
                        help="load the food-vertical dev fixture (no network)")
    parser.add_argument("--legacy-seed", action="store_true",
                        help="also load the older generic pipeline_output fixture")
    parser.add_argument("--portal", help=f"portal to scrape, or 'all' for {ACTIVE_PORTALS}")
    parser.add_argument("--limit", type=int, default=10, help="max items per portal")
    parser.add_argument("--stats", action="store_true", help="show database contents")
    parser.add_argument("--reclassify", action="store_true",
                        help="refresh category and urgency on existing rows "
                             "(use after editing rules.json)")
    parser.add_argument("--train-classifier", action="store_true",
                        help="build the corpus and train the TF-IDF baseline, "
                             "then exit (about 10 seconds)")
    parser.add_argument("--deep", action="store_true",
                        help="with --train-classifier, train DistilBERT "
                             "instead (slow; needs torch)")
    args = parser.parse_args()

    init_db()

    if args.train_classifier:
        train_classifier(deep=args.deep)
        return

    if args.stats:
        show_stats()
        return

    if args.reclassify_all:
        sync_categories()
        reclassify_all()
        show_stats()
        return

    if not args.seed and not args.legacy_seed and not args.portal:
        parser.print_help()
        return

    count = sync_categories()
    print(f"[categories] synced {count}")

    records: list[dict] = []
    if args.seed:
        food = load_food_fixture()
        records += food
        print(f"[seed] loaded {len(food)} food-vertical fixture records")
    if args.legacy_seed:
        legacy = load_fixture()
        records += legacy
        print(f"[seed] loaded {len(legacy)} legacy fixture records")
    if args.portal:
        portals = ACTIVE_PORTALS if args.portal.lower() == "all" else (args.portal,)
        for portal in portals:
            records += scrape_portal(portal, args.limit)

    if not records:
        print("[done] nothing to ingest")
        return

    stages = load_pipeline()
    result = persist(records, stages, reclassify=args.reclassify)
    print(f"\n[done] added {result['added']}, updated {result['updated']}, "
          f"skipped {result['skipped']} (already known)")
    show_stats()


if __name__ == "__main__":
    main()