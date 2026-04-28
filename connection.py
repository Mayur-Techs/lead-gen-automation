from __future__ import annotations

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from .models import Base

logger = logging.getLogger("leadgen.database")

# --------------------------------------------------------------------------- #
# The ONLY place DATABASE_URL is read. Never hardcode credentials.             #
# .env → DATABASE_URL=postgresql://user:pass@localhost:5432/leadgen            #
# --------------------------------------------------------------------------- #
DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    "postgresql://leadgen:leadgen@localhost:5432/leadgen",  # docker-compose default
)

engine = create_engine(
    DATABASE_URL,
    echo=False,          # set True to log every SQL statement (useful for debugging)
    pool_pre_ping=True,  # checks connection health before use — prevents stale connection errors
    pool_size=5,         # max 5 persistent connections in pool
    max_overflow=10,     # allow 10 extra connections under load, then queue/block
)

# SessionLocal is a factory. Call SessionLocal() to get a Session.
# autocommit=False → you control when data is committed (safe default)
# autoflush=False  → prevents implicit DB hits when you access relationships
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def init_db() -> None:
    """
    Create all tables defined in models.py if they don't exist.
    Safe to call on every startup — CREATE TABLE IF NOT EXISTS under the hood.
    Call this once in api/main.py on app startup.
    """
    logger.info("Initializing database schema…")
    Base.metadata.create_all(bind=engine)
    logger.info("Database schema ready.")


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """
    Context manager that yields a DB session with automatic commit/rollback.

    Usage:
        with get_db() as db:
            db.add(lead)
        # committed automatically, or rolled back on exception

    WHY context manager and not just return session?
    Forces the caller to handle cleanup. You can't forget to close the session.
    This is the same pattern as FastAPI's Depends(get_db).
    """
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("DB transaction rolled back due to: %s", exc)
        raise
    finally:
        db.close()


def get_db_for_fastapi() -> Generator[Session, None, None]:
    """
    Separate generator for FastAPI Depends() — FastAPI manages lifecycle differently.

    Usage in route:
        def create_lead(db: Session = Depends(get_db_for_fastapi)):
            ...
    """
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
