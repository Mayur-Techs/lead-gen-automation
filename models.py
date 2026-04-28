from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """All models inherit from this base — one source of truth for metadata."""
    pass


class Lead(Base):
    """
    A single business lead scraped from any source.

    WHY unique on email?
    If you scrape the same business from Google Maps, Yelp, and LinkedIn,
    you'd get 3 records. unique=True at the DB level prevents duplicates
    even if your Python dedup logic has a bug. Defense in depth.

    WHY score 0-100?
    Keeps scoring logic consistent. 0 = unknown/garbage, 100 = perfect.
    Anything above 70 is worth outreach. This threshold lives in scorer.py,
    not hardcoded here — single source of truth principle.
    """

    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True)   # unique prevents cross-source duplication
    phone = Column(String(20))
    website = Column(String(500))
    address = Column(Text)                                  # full address can be long, use Text
    source = Column(String(100), nullable=False)            # "google_maps", "linkedin", "yelp", etc.
    score = Column(Integer, default=0)                      # 0–100 quality score from scorer.py
    scraped_at = Column(DateTime, default=datetime.utcnow)
    is_duplicate = Column(Boolean, default=False)

    # --- Enrichment fields (populated by processor/cleaner.py later) ---
    industry = Column(String(100))                          # "logistics", "manufacturing", etc.
    employee_count = Column(String(50))                     # "10-50", "50-200" — string, sources vary
    is_contacted = Column(Boolean, default=False)           # updated by n8n workflow
    contacted_at = Column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<Lead id={self.id} name={self.name!r} "
            f"source={self.source!r} score={self.score}>"
        )
