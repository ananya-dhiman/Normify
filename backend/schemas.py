"""
Pydantic request / response models.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr


class PolicyOut(BaseModel):
    id: int
    title: str
    portal: Optional[str]
    category: Optional[str]
    summary: Optional[str]
    urgency: Optional[str]
    urgency_score: Optional[float]
    obligation: Optional[str]
    obligation_confidence: Optional[float]
    published_at: Optional[datetime]
    scraped_at: Optional[datetime]

    class Config:
        from_attributes = True


class SummariseRequest(BaseModel):
    text: str
    max_tokens: int = 200


class SummariseResponse(BaseModel):
    summary: str


class SubscribeRequest(BaseModel):
    email: EmailStr
    categories: list[str] = []


class SubscribeResponse(BaseModel):
    message: str
