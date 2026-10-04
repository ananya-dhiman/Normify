"""
GET /runs — crawl history.

Operational data about the scrapers: which portal ran, when, whether it
worked, how much it found. No user data, so it is public like everything
else the server holds.

This exists because of how the FSSAI scraper failed. It reported
"0 items found" on every category and carried on, and the pipeline behind it
kept working perfectly on stale data, so nothing anywhere said the crawl had
stopped producing. A scraper that returns nothing because a portal was
redesigned looks identical to a quiet week unless something records the
difference. `status` separates them: `empty` means it ran and found nothing,
`error` means it could not run at all.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from db import get_session
from models import ScrapeRun

router = APIRouter()


@router.get("/runs", tags=["Ops"])
def list_runs(
    portal: str | None = Query(None, description="Filter, e.g. FSSAI"),
    limit: int = Query(25, le=200),
    session: Session = Depends(get_session),
):
    stmt = select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(limit)
    if portal:
        stmt = stmt.where(ScrapeRun.portal == portal.upper())
    return {"runs": [r.as_dict() for r in session.scalars(stmt)]}


@router.get("/runs/health", tags=["Ops"])
def crawl_health(session: Session = Depends(get_session)):
    """
    The latest run per portal, with a plain reading of whether the crawl is
    healthy. Answers "are the scrapers still working" in one request.
    """
    latest_ids = (
        select(func.max(ScrapeRun.id))
        .group_by(ScrapeRun.portal)
        .scalar_subquery()
    )
    rows = list(session.scalars(
        select(ScrapeRun).where(ScrapeRun.id.in_(latest_ids))
    ))

    portals = {}
    for row in rows:
        data = row.as_dict()
        data["reading"] = {
            "ok": "working",
            "empty": "ran but found nothing, the portal may have changed",
            "error": "could not run",
            "running": "in progress",
        }.get(row.status, "unknown")
        portals[row.portal] = data

    failing = [p for p, d in portals.items() if d["status"] in ("empty", "error")]

    return {
        "portals": portals,
        "healthy": not failing and bool(portals),
        "needs_attention": failing,
        "note": (
            "No runs recorded yet. Start the scheduler, or run "
            "python scheduler.py --once"
            if not portals else
            f"{len(failing)} portal(s) need attention. Diagnose with "
            f"python diagnose_scraper.py <portal>"
            if failing else
            "All portals returned data on their last run."
        ),
    }