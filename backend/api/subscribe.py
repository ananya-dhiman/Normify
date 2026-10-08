"""
POST /subscribe — optional email digest opt-in.

This is the only endpoint that persists anything a user supplied, and it
stores an email plus a list of category names. There is no column that could
hold a company name, entity type, turnover or registration number, so no
amount of correlation against this table reveals who a subscriber is beyond
the address they chose to give.
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_session
from models import EmailSubscription
from schemas import SubscribeRequest, SubscribeResponse

router = APIRouter()

VALID_FREQUENCIES = {"daily", "weekly"}


@router.post("", response_model=SubscribeResponse)
@router.post("/", response_model=SubscribeResponse)
def subscribe(req: SubscribeRequest, session: Session = Depends(get_session)):
    if req.frequency not in VALID_FREQUENCIES:
        raise HTTPException(
            status_code=422,
            detail=f"frequency must be one of {sorted(VALID_FREQUENCIES)}",
        )

    existing = session.scalar(
        select(EmailSubscription).where(EmailSubscription.email == req.email)
    )
    if existing:
        existing.categories = req.categories
        existing.frequency = req.frequency
        session.commit()
        return SubscribeResponse(
            message="Subscription updated.",
            unsubscribe_token=existing.unsubscribe_token,
        )

    token = secrets.token_urlsafe(32)
    session.add(
        EmailSubscription(
            email=req.email,
            categories=req.categories,
            frequency=req.frequency,
            unsubscribe_token=token,
        )
    )
    session.commit()
    return SubscribeResponse(
        message="Subscribed. Category digests only; no profile data is held.",
        unsubscribe_token=token,
    )


@router.delete("/{token}")
def unsubscribe(token: str, session: Session = Depends(get_session)):
    """One-click unsubscribe. No authentication: the token is the authority."""
    row = session.scalar(
        select(EmailSubscription).where(EmailSubscription.unsubscribe_token == token)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Unknown unsubscribe token")
    session.delete(row)
    session.commit()
    return {"message": "Unsubscribed and record deleted."}
