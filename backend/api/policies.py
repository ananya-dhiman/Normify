"""
GET /policies — the public feed of processed government circulars.

No authentication. Everything served here is already public: these are
government circulars that anyone can download from the source portal. The
value Normify adds is that they are collected, classified and dated in one
place, not that they are secret.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from db import get_session
from models import Policy

router = APIRouter()


# Serve both "/policies" and "/policies/" so a cross-origin fetch never pays
# for a 307 redirect on every call.
@router.get("")
@router.get("/")
def list_policies(
    category: Optional[str] = Query(None, description="Filter by category label or slug"),
    urgency: Optional[str] = Query(None, description="low | medium | high | critical"),
    portal: Optional[str] = Query(None, description="e.g. FSSAI, CBIC, MCA"),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
):
    stmt = select(Policy)
    count_stmt = select(func.count()).select_from(Policy)

    if category:
        cond = (Policy.category == category) | (Policy.category_id == category)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if urgency:
        stmt = stmt.where(Policy.urgency == urgency.lower())
        count_stmt = count_stmt.where(Policy.urgency == urgency.lower())
    if portal:
        stmt = stmt.where(Policy.portal == portal.upper())
        count_stmt = count_stmt.where(Policy.portal == portal.upper())

    total = session.scalar(count_stmt) or 0

    # Newest first, with undated items falling back to scrape time.
    stmt = stmt.order_by(
        Policy.published_at.desc().nullslast(),
        Policy.scraped_at.desc(),
    ).limit(limit).offset(offset)

    items = [p.as_dict() for p in session.scalars(stmt)]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get("/{policy_id}")
def get_policy(policy_id: int, session: Session = Depends(get_session)):
    """Full record including the extracted circular text."""
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    data = policy.as_dict()
    data["raw_text"] = policy.raw_text
    return data
