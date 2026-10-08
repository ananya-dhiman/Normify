"""
SQLAlchemy table definitions.

Public government data only. There is deliberately no users table, no
profiles table and no checklists table: all of that lives in IndexedDB on
the user's device. A full compromise of this database exposes nothing that
was not already published on a government website.
"""
from datetime import datetime, timezone
import enum

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    Float,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UrgencyLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Policy(Base):
    """A single scraped and processed government circular."""

    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(512), nullable=False)
    source_url = Column(String(1024), nullable=True)
    portal = Column(String(128), nullable=True, index=True)

    # NLP pipeline output
    category = Column(String(128), nullable=True, index=True)   # display label
    category_id = Column(String(64), nullable=True, index=True)  # stable slug
    confidence = Column(Float, nullable=True)
    matched_keywords = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)  # generic summary, same for everyone
    urgency = Column(Enum(UrgencyLevel), default=UrgencyLevel.LOW, index=True)
    urgency_score = Column(Float, default=0.0)
    obligation = Column(String(32), nullable=True)     # "obligation" | "informational"
    obligation_confidence = Column(Float, nullable=True)

    raw_text = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True, index=True)
    scraped_at = Column(DateTime, default=_utcnow)

    # Identity of a document. The project moved off full-payload SHA-256 to
    # a timestamp and publication-date signature to keep incremental crawls
    # cheap; content_hash is retained only as a secondary tie-breaker for
    # documents that carry no usable date.
    doc_signature = Column(String(255), unique=True, nullable=True, index=True)
    content_hash = Column(String(64), nullable=True, index=True)

    # "scraped" for a document fetched from a government portal, "fixture"
    # for representative development data. Surfaced through the API so the UI
    # can badge sample rows and nobody mistakes a fixture for a real circular.
    provenance = Column(String(16), default="scraped", index=True)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source_url": self.source_url,
            "portal": self.portal,
            "category": self.category,
            "category_id": self.category_id,
            "confidence": self.confidence,
            "matched_keywords": self.matched_keywords or [],
            "summary": self.summary,
            "urgency": self.urgency.value if self.urgency else None,
            "urgency_score": self.urgency_score,
            "obligation": self.obligation,
            "obligation_confidence": self.obligation_confidence,
            "published_at": self.published_at.date().isoformat() if self.published_at else None,
            "scraped_at": self.scraped_at.isoformat() if self.scraped_at else None,
            "provenance": self.provenance or "scraped",
        }


class Category(Base):
    """Compliance category lookup. Public reference data."""

    __tablename__ = "categories"

    id = Column(String(64), primary_key=True)
    label = Column(String(255), nullable=False)
    keywords = Column(JSON, nullable=True)

    def as_dict(self) -> dict:
        return {"id": self.id, "label": self.label, "keywords": self.keywords or []}


class ScrapeRun(Base):
    """
    One execution of one portal's scraper.

    Operational data, not user data: which portal ran, when, whether it
    worked and how much it found. Kept so that "is the scraper still
    working" has an answer other than reading a terminal that has since been
    closed, and so a silent failure (a portal redesign returning zero items)
    is visible rather than merely quiet.
    """

    __tablename__ = "scrape_runs"

    id = Column(Integer, primary_key=True)
    portal = Column(String(32), nullable=False, index=True)
    trigger = Column(String(16), default="scheduled")  # scheduled | manual
    started_at = Column(DateTime, default=_utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(16), default="running")  # running|ok|empty|error
    items_found = Column(Integer, default=0)
    items_added = Column(Integer, default=0)
    duration_seconds = Column(Float, nullable=True)
    error = Column(Text, nullable=True)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "portal": self.portal,
            "trigger": self.trigger,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "status": self.status,
            "items_found": self.items_found,
            "items_added": self.items_added,
            "duration_seconds": self.duration_seconds,
            "error": self.error,
        }


class EmailSubscription(Base):
    """
    Opt-in digest subscriptions. The only table that touches anything a user
    supplied, and it holds an email plus a list of category names, nothing
    else. No link to any company profile exists or can be reconstructed.
    """

    __tablename__ = "email_subscriptions"

    id = Column(Integer, primary_key=True)
    email = Column(String(320), unique=True, nullable=False)
    categories = Column(JSON, nullable=True)
    frequency = Column(String(16), default="weekly")
    unsubscribe_token = Column(String(64), unique=True, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    # When this address was last sent a digest, and how many circulars it
    # carried. The timestamp is the window boundary for the next send, which
    # is what stops a subscriber receiving the same circular twice when a
    # scheduled run is retried or fired manually. Still no user data: a
    # timestamp against an address the subscriber supplied.
    last_sent_at = Column(DateTime, nullable=True)
    last_sent_count = Column(Integer, default=0)
