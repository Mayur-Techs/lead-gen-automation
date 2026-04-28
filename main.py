"""
Lead Gen Automation — CLI entry point.

Usage:
    python main.py --source google_maps --query "logistics companies Pune" --limit 50
    python main.py --source linkedin --query "import manager Mumbai" --limit 100
    python main.py --dry-run   # scrape + clean + score but don't write to DB

WHY a CLI entry point separate from the API?
The API (api/main.py) serves HTTP requests from n8n and dashboards.
This script runs the SCRAPE → CLEAN → SCORE → STORE pipeline on demand.
Same split as CWT: main.py (pipeline runner) vs api.py (HTTP layer).
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os

from dotenv import load_dotenv

from database import init_db
from database.connection import get_db
from database.models import Lead
from processor.cleaner import clean_batch
from processor.scorer import score_batch, SCORE_THRESHOLD_OUTREACH
from scraper.config import settings as scraper_settings
from utils.logger import setup_logging

# Load .env before anything else reads os.getenv()
load_dotenv()

logger = logging.getLogger("leadgen.main")


async def run_pipeline(
    source: str,
    query: str,
    limit: int,
    dry_run: bool,
) -> None:
    """
    Full pipeline: scrape → clean → score → store.
    Each step is isolated. A failure in one step doesn't corrupt the others.
    """
    logger.info("=" * 60)
    logger.info("Starting Lead Gen pipeline")
    logger.info("Source: %s | Query: %s | Limit: %d", source, query, limit)
    if dry_run:
        logger.info("DRY RUN — nothing will be written to DB")
    logger.info("=" * 60)

    # STEP 1: Scrape
    logger.info("[1/4] Scraping %s…", source)
    raw_leads = await _scrape(source, query, limit)
    logger.info("Scraped %d raw records", len(raw_leads))

    # STEP 2: Clean
    logger.info("[2/4] Cleaning…")
    clean_leads = clean_batch(raw_leads)
    logger.info("Clean: %d records after cleaning", len(clean_leads))

    # STEP 3: Score
    logger.info("[3/4] Scoring…")
    scored_leads = score_batch(clean_leads)
    outreach_ready = [l for l in scored_leads if l["score"] >= SCORE_THRESHOLD_OUTREACH]
    logger.info("Scored: %d outreach-ready leads (score ≥ %d)", len(outreach_ready), SCORE_THRESHOLD_OUTREACH)

    # STEP 4: Store
    if dry_run:
        logger.info("[4/4] DRY RUN — skipping DB write")
        for lead in outreach_ready[:5]:
            logger.info("  Sample: %s | %s | score=%d", lead["name"], lead.get("email"), lead["score"])
        return

    logger.info("[4/4] Writing to database…")
    stored, skipped = 0, 0
    with get_db() as db:
        for lead_data in scored_leads:
            # Idempotent insert — skip if email already exists
            # Same principle as CWT's INSERT OR IGNORE
            if lead_data.get("email"):
                existing = db.query(Lead).filter(Lead.email == lead_data["email"]).first()
                if existing:
                    skipped += 1
                    continue

            lead = Lead(**lead_data)
            db.add(lead)
            stored += 1

    logger.info("Stored: %d new leads | Skipped (duplicate): %d", stored, skipped)
    logger.info("Pipeline complete.")


async def _scrape(source: str, query: str, limit: int) -> list[dict]:
    """
    Dispatcher — routes to the right scraper based on source.
    Add new scrapers here as you build them out.
    """
    if source == "google_maps":
        from scraper.sources.google_maps import scrape_google_maps
        return await scrape_google_maps(query, limit)
    elif source == "linkedin":
        from scraper.sources.linkedin import scrape_linkedin
        return await scrape_linkedin(query, limit)
    else:
        raise ValueError(f"Unknown source: {source!r}. Valid: google_maps, linkedin")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lead Gen Automation Pipeline")
    parser.add_argument("--source", default="google_maps", choices=["google_maps", "linkedin"])
    parser.add_argument("--query", default="logistics companies Pune", help="Search query")
    parser.add_argument("--limit", type=int, default=50, help="Max leads to scrape")
    parser.add_argument("--dry-run", action="store_true", help="Don't write to DB")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING"])
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    setup_logging(level=args.log_level)

    # Validate config fails fast before any scraping starts
    scraper_settings.validate()
    init_db()

    asyncio.run(run_pipeline(
        source=args.source,
        query=args.query,
        limit=args.limit,
        dry_run=args.dry_run,
    ))
