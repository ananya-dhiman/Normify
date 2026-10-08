"""
Pydantic request and response models.

The `extra="forbid"` on SummariseRequest is load-bearing, not stylistic. It is
the server-side half of the privacy guarantee: even if a future client build
tried to attach a user_id, a profile object or an email to a summarisation
call, the request would be rejected at validation rather than quietly
accepted and logged.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    portal: Optional[str] = None
    category: Optional[str] = None
    category_id: Optional[str] = None
    summary: Optional[str] = None
    urgency: Optional[str] = None
    urgency_score: Optional[float] = None
    obligation: Optional[str] = None
    obligation_confidence: Optional[float] = None
    source_url: Optional[str] = None
    published_at: Optional[datetime] = None
    scraped_at: Optional[datetime] = None


class SummariseRequest(BaseModel):
    """The only field accepted. Anything else is a validation error."""

    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=20, max_length=20000)


class SummariseResponse(BaseModel):
    summary: str
    model: str
    stored: bool = False


class SubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    categories: list[str] = []
    frequency: str = "weekly"


class SubscribeResponse(BaseModel):
    message: str
    unsubscribe_token: str
