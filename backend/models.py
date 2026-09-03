"""
SQLAlchemy table definitions — policies only.
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Enum
from sqlalchemy.ext.declarative import declarative_base
import enum

Base = declarative_base()


class UrgencyLevel(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(512), nullable=False)
    source_url = Column(String(1024), nullable=True)
    portal = Column(String(128), nullable=True)        # e.g. "MCA", "SEBI", "RBI"
    category = Column(String(128), nullable=True)      # NLP-classified category
    summary = Column(Text, nullable=True)              # LLM-generated summary
    urgency = Column(Enum(UrgencyLevel), default=UrgencyLevel.LOW)
    urgency_score = Column(Float, default=0.0)
    obligation = Column(String(32), nullable=True)     # "obligation" | "informational"
    obligation_confidence = Column(Float, nullable=True)
    raw_text = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    hash = Column(String(64), unique=True, nullable=True)  # dedup hash
