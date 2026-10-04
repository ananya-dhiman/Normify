"""
GET /rules and GET /categories — the public rulebook.

The rulebook is the compliance knowledge base: which obligation applies to
which kind of entity, when it falls due, and what the penalty is. It contains
no user data, so it is served openly and cached aggressively by the client.

The client downloads this once and evaluates it against the locally stored
profile. That split is what lets Normify personalise without the server
knowing who it is personalising for.
"""
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response

router = APIRouter()

RULES_PATH = Path(__file__).parent.parent / "engine" / "rules.json"


@lru_cache(maxsize=1)
def _load_rulebook() -> dict:
    if not RULES_PATH.exists():
        raise FileNotFoundError(f"rulebook missing at {RULES_PATH}")
    with open(RULES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


@router.get("/rules")
def get_rules(response: Response):
    """The full rulebook: bracket scales, categories, urgency signals, rules."""
    try:
        book = _load_rulebook()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Public, immutable between deploys: let the browser and any CDN hold it.
    response.headers["Cache-Control"] = "public, max-age=3600"
    return book


@router.get("/rules/{rule_id}")
def get_rule(rule_id: str):
    book = _load_rulebook()
    for rule in book.get("rules", []):
        if rule["id"] == rule_id:
            return rule
    raise HTTPException(status_code=404, detail="Rule not found")


@router.get("/categories")
def get_categories(response: Response):
    book = _load_rulebook()
    response.headers["Cache-Control"] = "public, max-age=3600"
    return book.get("categories", [])
