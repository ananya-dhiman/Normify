"""
GET /policies — list and retrieve regulatory policies.
"""
from fastapi import APIRouter, Query
from typing import Optional

router = APIRouter()

# In-memory stub — replace with DB session in production
_POLICIES: list[dict] = []


@router.get("/")
async def list_policies(
    category: Optional[str] = Query(None),
    urgency: Optional[str] = Query(None),
    limit: int = Query(20, le=100),
    offset: int = Query(0),
):
    results = _POLICIES
    if category:
        results = [p for p in results if p.get("category") == category]
    if urgency:
        results = [p for p in results if p.get("urgency") == urgency]
    return {"total": len(results), "items": results[offset: offset + limit]}


@router.get("/{policy_id}")
async def get_policy(policy_id: int):
    for p in _POLICIES:
        if p.get("id") == policy_id:
            return p
    return {"error": "Not found"}, 404
