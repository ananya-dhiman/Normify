"""
api/routes.py -- Flask routes / API endpoints

Endpoints:
  GET  /health              -- {"status": "ok"} + list of available scrapers
  POST /scrape/<source>     -- Run one scraper, return results as JSON
  POST /scrape/all          -- Run all scrapers, return combined results

Query params (apply to all /scrape/* endpoints):
  ?quick=true   Caps each scraper at 3 items and skips PDF downloads.
                Use this for fast functional testing. Without it, scrapers
                run fully (30 items + 2s delays + PDF downloads = slow).

Valid source names: mca, gst, cbic, income_tax, epf, rbi, sebi, fssai, rss

Response format:
  {
    "status":  "success" | "error",
    "source":  "<source name>",
    "count":   <number of items>,
    "results": [ {"title", "url", "source", "raw_text", "scraped_at", "date_str"}, ... ]
  }
"""

from flask import Blueprint, jsonify, request
from datetime import datetime

from scrapers import SCRAPER_REGISTRY
from api.storage import save_results

bp = Blueprint("api", __name__)

# Max items per scraper in quick mode
QUICK_MODE_LIMIT = 3


def raw_update_to_dict(u, quick: bool = False) -> dict:
    """Convert a RawUpdate dataclass to a JSON-serialisable dict.

    Args:
        quick: If True, truncate raw_text to 300 chars (fast preview).
               If False (full mode), include up to 5000 chars of extracted content.
    """
    max_text = 300 if quick else 5000
    return {
        "title":              u.title,
        "url":                u.url,
        "source":             u.source,
        "raw_text":           u.raw_text[:max_text] if u.raw_text else "",
        "scraped_at":         u.scraped_at.isoformat() if u.scraped_at else "",
        "date_str":           u.date_str,
        "content_type":       getattr(u, "content_type", "regulatory"),
        "is_noise":           getattr(u, "is_noise", False),
        "extraction_method":  getattr(u, "extraction_method", ""),
        "extraction_quality": getattr(u, "extraction_quality", ""),
        "extraction_words":   getattr(u, "extraction_words", 0),
    }


def is_quick() -> bool:
    """Return True if ?quick=true is present in the request query string."""
    return request.args.get("quick", "").lower() == "true"


def apply_quick_mode(updates: list) -> list:
    """In quick mode, cap results and strip raw_text (no PDFs were fetched)."""
    return updates[:QUICK_MODE_LIMIT]


def patch_scraper_for_quick(scraper_class):
    """
    Monkey-patch the scraper's fetch_pdf_text to return '' immediately.
    This skips all PDF downloads so the scrape is near-instant.
    Also patches safe_get to reduce the result cap to QUICK_MODE_LIMIT per page.
    """
    original_fetch_pdf = scraper_class.fetch_pdf_text

    class QuickScraper(scraper_class):
        def fetch_pdf_text(self, url: str) -> str:
            # Skip PDF download entirely in quick mode
            return "[PDF skipped in quick mode]"

    return QuickScraper


@bp.route("/health", methods=["GET"])
def health():
    """Liveness check -- always fast."""
    return jsonify({
        "status": "ok",
        "server": "Normify Scraper API",
        "time": datetime.utcnow().isoformat(),
        "available_scrapers": list(SCRAPER_REGISTRY.keys()),
        "tip": "Add ?quick=true to /scrape/* for fast testing (3 items, no PDFs)",
    })


@bp.route("/scrape/all", methods=["POST"])
def scrape_all():
    """
    Run all registered scrapers and return combined results.

    WARNING: Without ?quick=true this is VERY slow (can take 10+ minutes)
    because of 2s polite delays + PDF downloads across all portals.

    Recommended for testing: POST /scrape/all?quick=true
    This caps each scraper at 3 items and skips PDF downloads -- completes in ~30s.
    """
    quick = is_quick()
    combined = []
    summary = {}

    for source, scraper_class in SCRAPER_REGISTRY.items():
        try:
            klass = patch_scraper_for_quick(scraper_class) if quick else scraper_class
            updates = klass().scrape()
            if quick:
                updates = apply_quick_mode(updates)
            summary[source] = len(updates)
            combined.extend([raw_update_to_dict(u, quick=quick) for u in updates])
            print(f"[API/all] {source}: {len(updates)} items {'(quick)' if quick else ''}")
        except Exception as e:
            print(f"[API/all] Error in '{source}': {e}")
            summary[source] = f"ERROR: {str(e)[:100]}"

    mode = "quick" if quick else "full"
    saved_path = save_results("all", combined, mode)

    return jsonify({
        "status":    "success",
        "mode":      mode,
        "total":     len(combined),
        "by_source": summary,
        "saved_to":  saved_path,
        "results":   combined,
    })


@bp.route("/scrape/<source>", methods=["POST"])
def scrape_one(source: str):
    """
    Run a single scraper by name.

    For fast testing: POST /scrape/rss?quick=true
    Full run:         POST /scrape/cbic  (may take 1-2 min)
    """
    source = source.lower()

    if source not in SCRAPER_REGISTRY:
        return jsonify({
            "status":  "error",
            "message": f"Unknown source '{source}'. Valid: {list(SCRAPER_REGISTRY.keys())}",
        }), 400

    try:
        quick = is_quick()
        klass = patch_scraper_for_quick(SCRAPER_REGISTRY[source]) if quick else SCRAPER_REGISTRY[source]
        updates = klass().scrape()
        if quick:
            updates = apply_quick_mode(updates)

        mode = "quick" if quick else "full"
        result_dicts = [raw_update_to_dict(u, quick=quick) for u in updates]
        saved_path = save_results(source, result_dicts, mode)

        return jsonify({
            "status":   "success",
            "source":   source,
            "mode":     mode,
            "count":    len(updates),
            "saved_to": saved_path,
            "results":  result_dicts,
        })
    except Exception as e:
        return jsonify({
            "status":  "error",
            "source":  source,
            "message": str(e),
        }), 500
