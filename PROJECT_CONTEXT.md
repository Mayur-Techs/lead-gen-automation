# LEAD GEN AUTOMATION SYSTEM — COMPLETE PROJECT CONTEXT
## AI Handoff Document | Day 3 of 30-Day Financial Freedom Plan

---

## WHO IS BUILDING THIS AND WHY

The developer is an AI Python Backend Automation Engineer, Day 3 of a 30-day financial
freedom plan. The broader goal is to reach $1M ARR with a product called FreightGuard —
an AI-powered freight invoice audit platform. This lead-gen automation system is the
acquisition engine that feeds FreightGuard: it finds Indian import/logistics companies,
scores them by quality, and automates outreach via n8n workflows.

The developer has already built:
- Day 1–2: CWT Logistics Agent using the Hermes Framework — a custom 7-agent AI pipeline
  that reads shipping PDFs, extracts invoice data using LLMs via OpenRouter, fetches live
  market freight rates via Apify, and generates overcharge audit reports. Built with:
  async/await, asyncio.Semaphore, Pydantic BaseModel, SQLite, imaplib for email ingestion,
  structured logging, exponential backoff retry, idempotent deduplication.

Every architectural decision in this lead-gen repo mirrors those patterns intentionally.

---

## WHAT THIS REPO IS

Repository name: `lead-gen-automation`
Purpose: Automatically scrape business leads from Google Maps and LinkedIn, clean and
normalize the raw data, score each lead 0–100 for quality, store them in PostgreSQL,
and expose a REST API so n8n workflows can read leads, send outreach, and mark contacts.

The full pipeline flow is:
```
SCRAPE (Apify/httpx) → CLEAN (regex + validation) → SCORE (weighted signals)
→ STORE (PostgreSQL via SQLAlchemy) → SERVE (FastAPI REST API)
→ AUTOMATE (n8n reads API, sends outreach, calls PATCH /contacted)
```

---

## TOTAL FILES CREATED: 31 FILES

### Breakdown by category:
- Core Python source files: 18
- Configuration files: 5
- Infrastructure files: 2 (Dockerfile, docker-compose.yml)
- Test files: 3
- Documentation files: 3

---

## FILE-BY-FILE EXPLANATION

---

### 1. `database/models.py`

**What it is:** The single SQLAlchemy model defining the `leads` table in PostgreSQL.

**What's inside:**
- `Base` class using SQLAlchemy's new `DeclarativeBase` (SQLAlchemy 2.0 style)
- `Lead` model with these columns:
  - `id` — Integer primary key, auto-increment, indexed
  - `name` — String(255), NOT NULL — business name
  - `email` — String(255), UNIQUE, indexed — the deduplication anchor
  - `phone` — String(20)
  - `website` — String(500)
  - `address` — Text (not String — addresses can exceed 255 chars)
  - `source` — String(100), NOT NULL — which platform it came from: "google_maps", "linkedin", "yelp"
  - `score` — Integer, default 0 — quality score 0 to 100 assigned by scorer.py
  - `scraped_at` — DateTime, default datetime.utcnow — when the record was created
  - `is_duplicate` — Boolean, default False — set True if dedup logic catches it
  - `industry` — String(100), nullable — "logistics", "manufacturing", etc.
  - `employee_count` — String(50), nullable — stored as string ("10-50") because sources vary
  - `is_contacted` — Boolean, default False — updated by n8n after outreach
  - `contacted_at` — DateTime, nullable — set when is_contacted becomes True

**Key design decision:** `email` has `unique=True` at the database level. This is deliberate:
if the same business is scraped from Google Maps, Yelp, and LinkedIn, you get 3 raw records
but only 1 DB row. The constraint enforces deduplication even if Python-level logic fails.
This is called defense-in-depth — same principle used in CWT's `INSERT OR IGNORE`.

---

### 2. `database/connection.py`

**What it is:** Everything needed to connect to PostgreSQL — engine, session factory,
and two session patterns for different use cases.

**What's inside:**

`DATABASE_URL` — Read from environment variable `os.getenv("DATABASE_URL")`. Default is
`postgresql://leadgen:leadgen@localhost:5432/leadgen` which matches the docker-compose
service. This is the ONLY place in the entire codebase where the DB URL is read.
Never hardcoded anywhere else. Same env-var-for-secrets pattern from CWT.

`engine` — SQLAlchemy `create_engine` with:
- `pool_pre_ping=True` — checks if connection is alive before using it. Prevents "stale
  connection" errors after the DB restarts or a long idle period.
- `pool_size=5` — keeps 5 persistent connections open (connection pooling).
- `max_overflow=10` — allows 10 extra connections under heavy load, then queues.
- `echo=False` — set to True during debugging to log every SQL statement.

`SessionLocal` — `sessionmaker` factory with `autocommit=False` and `autoflush=False`.
Call `SessionLocal()` to get a session. You manage commit/rollback manually.

`init_db()` — Calls `Base.metadata.create_all(bind=engine)`. Creates all tables from
models.py if they don't already exist. Safe to call on every startup. Called once in
`api/main.py` at startup event.

`get_db()` — A `@contextmanager` for use in the CLI pipeline (`main.py`).
Usage: `with get_db() as db: db.add(lead)` — automatically commits on success,
rolls back on any exception, always closes the session in the `finally` block.
You physically cannot forget to close the session.

`get_db_for_fastapi()` — A plain generator for use with FastAPI's `Depends()` system.
FastAPI calls `next()` and `close()` on generators automatically. Same session pool,
different lifecycle management.

---

### 3. `database/__init__.py`

**What it is:** Package init that re-exports the public API of the database module.

**What's inside:** Imports and re-exports `Base`, `Lead`, `get_db`, `get_db_for_fastapi`,
`init_db`. Means callers write `from database import Lead, init_db` instead of
`from database.models import Lead` and `from database.connection import init_db`.
Clean import interface — same pattern used in CWT's `app/__init__.py`.

---

### 4. `database/MIGRATIONS_README.md`

**What it is:** Documentation explaining why Alembic migrations are needed and the
exact commands to use.

**What's inside:** Explains the problem with `create_all()` alone (can't alter existing
tables without data loss), how Alembic generates versioned migration scripts committed to
git, and the four commands every developer needs:
- `alembic revision --autogenerate -m "description"` — auto-generates migration from model diff
- `alembic upgrade head` — apply all pending migrations
- `alembic downgrade -1` — roll back last migration
- `alembic current` — show current schema version

Not yet initialized (Day 4 task) — the README explains the setup steps.

---

### 5. `scraper/config.py`

**What it is:** Single source of truth for all scraper configuration. Uses Python
`dataclass` (not Pydantic) because this is internal config, not external data.

**What's inside:**
- `apify_api_token` — read from `APIFY_API_TOKEN` env var. Used by google_maps.py
  to authenticate with the Apify API (same Apify used in CWT's market_intel_agent.py).
- `google_maps_api_key` — read from `GOOGLE_MAPS_API_KEY` env var.
- `max_concurrent_requests` — read from `MAX_CONCURRENT_REQUESTS` env var, default 3.
  Passed to `asyncio.Semaphore` in engine.py.
- `request_delay_seconds` — read from `REQUEST_DELAY_SECONDS` env var, default 1.5.
  Added between requests to avoid IP bans.
- `enabled_sources` — read from `ENABLED_SOURCES` env var as comma-separated string,
  split into list. Default: `["google_maps"]`.
- `raw_output_dir` — where to write raw scraped JSON before DB insertion.

`validate()` method — raises `EnvironmentError` immediately if `apify_api_token` is empty.
This is the "fail fast" pattern from CWT: detect misconfiguration on startup, not
3 minutes into a scraping run.

`settings` — module-level singleton. Import this everywhere: `from scraper.config import settings`.
This ensures all modules read from the same object.

---

### 6. `scraper/engine.py`

**What it is:** Reusable async HTTP engine used by all scraper sources. Handles
rate limiting, retries, and concurrent batching.

**What's inside:**

`ScraperEngine` class implements the async context manager protocol (`__aenter__` /
`__aexit__`). This forces proper lifecycle — the `httpx.AsyncClient` is opened when
you enter the `async with` block and closed when you exit, even on exceptions.

`__init__` — Creates `asyncio.Semaphore(settings.max_concurrent_requests)`. The semaphore
is the rate-limiting mechanism. Without it, `asyncio.gather` fires all requests
simultaneously — 500 leads = 500 concurrent requests = IP ban. With semaphore(3), only
3 run at a time; the rest queue. Identical to CWT's semaphore pattern for OpenRouter.

`fetch(url, params)` — Single URL fetch with 3 retry attempts and exponential backoff:
- Attempt 1: waits 1.0 second if it fails
- Attempt 2: waits 2.0 seconds if it fails
- Attempt 3: waits 4.0 seconds if it fails — then raises RuntimeError
- On 429 (rate limited): logs warning and backs off
- On other HTTP errors: logs and re-raises immediately (no retry — it's a real error)
- On network errors: retries with backoff

`scrape_batch(targets)` — Takes a list of `{url, params}` dicts. Runs all with
`asyncio.gather` (concurrent but semaphore-limited). Failed individual targets return
`None` and are filtered out. The batch never fails entirely because of one bad URL.
Returns only successful results.

---

### 7. `scraper/__init__.py`

**What it is:** Package init exporting `ScraperEngine`.

---

### 8. `scraper/sources/google_maps.py`

**What it is:** The first concrete scraper implementation. Uses Apify's
`compass/crawler-google-places` actor — same Apify pattern from CWT's
`market_intel_agent.py` (run actor → wait for completion → download dataset).

**What's inside:**

`scrape_google_maps(query, limit)` — Async function. Creates `ApifyClient` with the
API token from `scraper/config.py`. Calls the Google Maps actor with:
- `searchStringsArray` — the search query (e.g., "logistics companies Pune")
- `maxCrawledPlacesPerSearch` — the limit
- `countryCode: "in"` — targeting India for FreightGuard's beachhead market
- Various flags set to False to reduce payload size

Calls `client.actor(ACTOR_ID).call(run_input=run_input)` — synchronous Apify call
that blocks until the actor run completes (internally polls). Then iterates the
result dataset and maps each item through `_normalize_google_maps_item()`.

`_normalize_google_maps_item(item)` — Maps Apify's output field names to the standard
lead dict shape used everywhere in this codebase. This isolation means `cleaner.py`
never has to know what Apify calls its fields. If Apify changes their field names,
only this one function needs updating.

**Status:** Stub-ready. Runs correctly when `APIFY_API_TOKEN` is set. Day 4 will
add error handling and pagination.

---

### 9. `scraper/sources/linkedin.py`

**What it is:** Placeholder file for the LinkedIn scraper. Empty — Day 4 implementation.

---

### 10. `scraper/sources/__init__.py`

**What it is:** Package init for the sources sub-package.

---

### 11. `processor/cleaner.py`

**What it is:** Data normalization module. Takes raw scraped dicts, normalizes every
field, discards unfixable records, and returns clean dicts ready for scoring.

**What's inside:**

Three compiled regex patterns defined at module level (compiled once, reused):
- `_PHONE_RE` — strips everything from a phone string except digits, +, -, (, ), space
- `_EMAIL_RE` — validates email format
- `_URL_RE` — validates URL format

`clean_lead(raw)` → `dict | None`:
- Extracts `name` → strips whitespace, title-cases it, enforces 255 char limit
- If name is empty after cleaning: returns `None` (not an exception — bad records are
  expected, not exceptional)
- Validates email with regex — invalid email becomes `None`
- Strips phone to safe characters, enforces 20 char limit
- Prepends `https://` to URLs that lack a scheme — `acme.com` becomes `https://acme.com`
- Validates URL with regex — invalid URLs become `None`
- If no contact method remains (no email, no phone, no website): returns `None`
- Otherwise returns clean dict with standardized field names

`clean_batch(raw_records)` — Runs `clean_lead` on each record, filters out `None` results,
logs how many were discarded, returns only valid clean records.

Private helpers `_clean_name`, `_clean_email`, `_clean_phone`, `_clean_url`,
`_clean_address` — each handles exactly one field type. Single responsibility per function.

**Design decision:** Returns `None` instead of raising on bad records because bad records
are the normal case when scraping at scale. Raising would abort the whole batch.

---

### 12. `processor/scorer.py`

**What it is:** Quality scoring module. Assigns a 0–100 integer score to each cleaned
lead based on weighted signals.

**What's inside:**

Two threshold constants (public, importable):
- `SCORE_THRESHOLD_OUTREACH = 60` — minimum score for a lead to be worth contacting
- `SCORE_THRESHOLD_HIGH = 80` — high priority lead

These live here, not in models.py or config.py — single source of truth. Import them
anywhere that needs to filter by threshold.

`_WEIGHTS` dict — must sum to 100:
- `has_email: 30` — email is most valuable (enables direct outreach)
- `has_phone: 20`
- `has_website: 15` — proves the business is real
- `has_address: 10`
- `name_quality: 10` — junk names ("N/A", "Test", "Unknown") get 0 for this signal
- `source_premium: 15` — LinkedIn and Google Maps get full points; unknown sources get 7

`_JUNK_NAMES` set — "test", "n/a", "na", "unknown", "null", "none", "sample". Any lead
whose name (lowercased) is in this set loses the `name_quality` points.

`score_lead(lead)` — Adds points for each present/valid signal. Caps at 100 with `min()`.

`score_batch(leads)` — Runs `score_lead` on each lead, adds `score` key in-place, logs
summary of how many are high priority vs outreach-ready.

**Pipeline order enforced in comments:** Scoring happens AFTER cleaning. Scoring dirty
data gives wrong results. The pipeline order scrape → clean → score is mandatory.

---

### 13. `processor/__init__.py`

**What it is:** Package init re-exporting `clean_lead`, `clean_batch`, `score_lead`,
`score_batch` as the public interface.

---

### 14. `api/main.py`

**What it is:** FastAPI application entry point. Creates the app, configures CORS,
registers routes, handles startup/shutdown events.

**What's inside:**

Calls `setup_logging()` immediately at module load — before any other import creates a
logger. Sets log level from `LOG_LEVEL` env var (default "INFO").

`FastAPI(...)` — app instance with title, description, version, and Swagger UI enabled
at `/docs`, ReDoc at `/redoc`.

`CORSMiddleware` — allows requests from origins listed in `CORS_ORIGINS` env var.
Default allows `localhost:3000` (dashboard) and `localhost:5678` (n8n). Comma-separated
string split into a list.

`@app.on_event("startup")` — Runs once when the server starts. Calls `init_db()` which
creates all PostgreSQL tables from `database/models.py` if they don't exist.

`@app.on_event("shutdown")` — Logs graceful shutdown.

`app.include_router(leads_router, prefix="/api/v1")` — All lead routes are under `/api/v1/`.

`GET /health` — Returns `{"status": "ok", "version": "0.1.0"}`. Used by Docker health
checks and external monitoring.

---

### 15. `api/routes/leads.py`

**What it is:** All CRUD routes for the Lead resource. The entire HTTP interface between
the outside world and the leads database.

**Pydantic schemas (separate from SQLAlchemy models):**

`LeadCreate` — Input schema for POST requests. Only includes fields a caller can set:
name, email, phone, website, address, source, score. Does NOT include id, scraped_at,
is_contacted, contacted_at — these are server-managed.

`LeadResponse` — Output schema for all responses. Has `class Config: from_attributes = True`
which lets Pydantic read from SQLAlchemy model attributes directly.

**Why separate Pydantic and SQLAlchemy models?** SQLAlchemy models are for the DB layer.
Pydantic models define the HTTP contract. Mixing them creates tight coupling and
security risks — you could accidentally expose internal fields like `is_duplicate` or
allow callers to set `contacted_at` directly.

**Routes implemented:**

`GET /api/v1/leads/` — List leads with query parameter filters:
- `min_score` (0–100, default 0)
- `source` (e.g., "linkedin")
- `is_contacted` (true/false)
- `limit` (default 50, max 500) and `offset` for pagination
Always filters out `is_duplicate=True` records. Orders by `score DESC`.

`GET /api/v1/leads/{lead_id}` — Single lead by ID. Returns 404 if not found.

`POST /api/v1/leads/` — Create a lead. Checks for duplicate email first, returns 409
Conflict if found. This is the idempotent behavior — same email can't create two records.
Returns 201 Created on success.

`PATCH /api/v1/leads/{lead_id}/contacted` — Marks a lead as contacted. Sets
`is_contacted=True` and `contacted_at=datetime.utcnow()`. This is called by n8n after
it sends the outreach message. Returns 404 if lead not found.

`GET /api/v1/leads/stats/summary` — Aggregate dashboard stats using SQLAlchemy `func`:
- `total_leads` — count of all non-duplicate leads
- `contacted` — count where `is_contacted=True`
- `not_contacted` — total minus contacted
- `average_score` — `func.avg(Lead.score)` rounded to 1 decimal
- `by_source` — dict of `{source_name: count}` grouped by source

---

### 16. `api/routes/__init__.py`

**What it is:** Re-exports `leads_router` as the public interface of the routes package.
`api/main.py` does `from api.routes import leads_router`.

---

### 17. `api/__init__.py`

**What it is:** Empty package init marking `api/` as a Python package.

---

### 18. `utils/logger.py`

**What it is:** Centralized logging configuration. Called once at startup, all module
loggers (`logging.getLogger("leadgen.X")`) automatically inherit the config.

**What's inside:**

`setup_logging(level)` — Configures the root logger:
- Creates `logs/` directory if it doesn't exist
- `Formatter` with timestamp + level + logger name + message
- Console handler to stdout — human-readable during development
- File handler to `logs/leadgen.log` — persists logs for production debugging
- Quiets noisy libraries: `httpx`, `sqlalchemy.engine`, `uvicorn.access` set to WARNING

Every module in the project uses `logger = logging.getLogger("leadgen.module_name")`.
Named loggers form a hierarchy — `leadgen.scraper.engine` is a child of `leadgen.scraper`
is a child of `leadgen`. Setting level on the root propagates down.

Uses `%s` format strings (not f-strings) because the string is only built if the log
level is active. f-strings are always evaluated even if DEBUG is off.

---

### 19. `utils/__init__.py`

**What it is:** Re-exports `setup_logging`.

---

### 20. `main.py` (root level)

**What it is:** CLI entry point to run the full scrape → clean → score → store pipeline
from the command line. Separate from the API server.

**What's inside:**

`argparse` setup with:
- `--source` (choices: google_maps, linkedin)
- `--query` (the search string, e.g., "logistics companies Pune")
- `--limit` (max leads to scrape, default 50)
- `--dry-run` (runs the full pipeline but skips DB write — for testing)
- `--log-level` (DEBUG/INFO/WARNING)

`run_pipeline(source, query, limit, dry_run)` — async function orchestrating 4 steps:
1. `_scrape(source, query, limit)` — dispatches to the correct scraper source
2. `clean_batch(raw_leads)` — normalizes all records, discards garbage
3. `score_batch(clean_leads)` — scores all records, adds `score` key
4. DB write loop — for each scored lead, checks if email already exists in DB;
   if it does, increments `skipped` counter; if not, creates `Lead` object and adds it.
   Uses `with get_db() as db:` context manager for the entire batch (one transaction).

Dry run mode: executes steps 1–3 but logs a sample of 5 leads instead of writing to DB.
Useful for validating scraper output without polluting the database.

`_scrape(source, query, limit)` — dispatcher function. Imports the correct source module
dynamically and calls it. Adding a new scraper source means adding one `elif` branch here.

Startup sequence:
1. `load_dotenv()` — loads `.env` file
2. `setup_logging()` — configures logging
3. `scraper_settings.validate()` — fails fast if API token missing
4. `init_db()` — ensures DB tables exist
5. `asyncio.run(run_pipeline(...))` — runs the async pipeline

---

### 21. `tests/test_processor.py`

**What it is:** Unit tests for `cleaner.py` and `scorer.py`. 11 tests total.
All 11 pass. No database, no network, no Docker required.

**Tests in `TestCleanLead`:**
- `test_valid_lead_passes_through` — verifies name is title-cased and stripped,
  email is lowercased, URL gets https prepended
- `test_no_name_returns_none` — empty name → returns None
- `test_no_contact_info_returns_none` — name only, no email/phone/website → returns None
- `test_invalid_email_is_stripped` — "not-an-email" becomes None, lead still valid
  because phone is present
- `test_url_without_scheme_gets_https` — "www.testco.com" → "https://www.testco.com"
- `test_clean_batch_filters_nones` — batch of 3 raw records, 2 invalid, returns only 1

**Tests in `TestScoreLead`:**
- `test_perfect_lead_scores_high` — lead with all fields from LinkedIn scores ≥ 60
- `test_email_only_lead_has_reasonable_score` — email(30) + name(10) + source_half(7) = 47
- `test_junk_name_loses_name_points` — "N/A" scores lower than "Real Business"
- `test_score_never_exceeds_100` — maximum possible signals capped at 100
- `test_premium_source_scores_higher_than_unknown` — LinkedIn > random_site

---

### 22. `tests/test_api.py`

**What it is:** Integration tests for all FastAPI routes. Uses `TestClient` from
FastAPI and in-memory SQLite instead of PostgreSQL — no Docker needed to run tests.

**Test setup:**
- Creates a test SQLAlchemy engine using `sqlite:///:memory:`
- `override_get_db()` function replaces the real `get_db_for_fastapi` via
  `app.dependency_overrides` — FastAPI's built-in dependency injection override system
- `setup_test_db` fixture runs before each test: creates all tables, drops them after.
  Tests are fully isolated.
- `client` fixture creates `TestClient(app)` with the override active

**Tests in `TestHealthCheck`:**
- `test_health_returns_ok` — GET /health returns 200 with `status: "ok"`

**Tests in `TestLeadsRoutes`:**
- `test_create_lead` — POST creates a lead, returns 201, correct fields
- `test_duplicate_email_returns_409` — POST with same email returns 409
- `test_list_leads` — GET / returns list with correct count
- `test_filter_by_min_score` — GET /?min_score=70 filters correctly
- `test_get_lead_by_id` — GET /{id} returns correct lead
- `test_get_nonexistent_lead_returns_404` — GET /99999 returns 404
- `test_mark_contacted` — PATCH /{id}/contacted sets is_contacted=True and contacted_at
- `test_stats_summary` — GET /stats/summary returns correct totals and by_source dict

---

### 23. `tests/__init__.py`

**What it is:** Empty package init for the tests directory.

---

### 24. `Dockerfile`

**What it is:** Multi-stage production Docker build for the FastAPI service.

**Stage 1 (builder):** `python:3.12-slim` with `gcc` and `libpq-dev` installed (needed
to compile `psycopg2`). Installs all packages from `requirements.txt` into `/install`
prefix. The `--prefix` flag isolates installed packages so they can be copied cleanly.

**Stage 2 (runtime):** Fresh `python:3.12-slim` with only `libpq5` (runtime PostgreSQL
lib, no compiler). Copies installed packages from builder's `/install` into `/usr/local`.
Copies application code. Creates `logs/` directory. Creates a non-root user `appuser`
and changes ownership — never run production containers as root.

CMD runs `uvicorn api.main:app` with 2 workers on port 8000.

**Why multi-stage?** Single-stage with build tools = 800MB+ image.
Multi-stage = ~150MB image. Smaller attack surface, faster pulls, lower storage costs.

---

### 25. `docker-compose.yml`

**What it is:** Complete local development stack. One command starts everything:
`docker compose up --build`

**Services:**

`api` — Builds from Dockerfile. Port 8000. Reads DATABASE_URL pointing to `db` service.
Mounts `./logs` for log persistence. Depends on `db` being healthy before starting.

`db` — `postgres:16-alpine`. Port 5432. Credentials: `leadgen/leadgen/leadgen`.
Has a healthcheck using `pg_isready` — the API won't start until PostgreSQL is accepting
connections. Data persists in `postgres_data` Docker volume across restarts.

`n8n` — `n8nio/n8n:latest`. Port 5678. Basic auth enabled (admin/admin — change before
exposing publicly). Configured to use the same PostgreSQL instance for its own data
(n8n stores workflow definitions and execution history in DB). Mounts `./workflows/`
directory so n8n exports can be version-controlled.

`pgadmin` — `dpage/pgadmin4`. Port 5050. Has `profiles: [dev]` — only starts with
`docker compose --profile dev up`. Not running in standard dev to save resources.

**Volumes:** `postgres_data` (PostgreSQL data), `n8n_data` (n8n config and credentials).

---

### 26. `requirements.txt`

**What it is:** All Python dependencies with pinned versions.

**Key packages:**
- `fastapi==0.115.0` — web framework
- `uvicorn[standard]==0.30.6` — ASGI server
- `sqlalchemy==2.0.35` — ORM (using 2.0 API, not legacy 1.x)
- `psycopg2-binary==2.9.9` — PostgreSQL driver
- `alembic==1.13.3` — database migrations (Day 4 setup)
- `httpx==0.27.2` — async HTTP client (replaces aiohttp from CWT, modern alternative)
- `pydantic==2.9.2` — data validation (same Pydantic used in CWT models.py)
- `pydantic-settings==2.5.2` — settings management
- `python-dotenv==1.0.1` — loads .env file
- `beautifulsoup4==4.12.3` — HTML parsing
- `playwright==1.47.0` — headless browser for JS-heavy sites (future use)
- `apify-client==1.8.1` — same Apify client used in CWT
- `pytest==8.3.3` + `pytest-asyncio==0.24.0` — testing
- `ruff==0.6.9` — linter and formatter (replaces black + flake8 in one tool)

---

### 27. `.env.example`

**What it is:** Template showing all required environment variables without actual secrets.
This file IS committed to git. The actual `.env` file is NOT committed (in .gitignore).

**Variables defined:**
- `DATABASE_URL` — PostgreSQL connection string
- `APIFY_API_TOKEN` — from apify.com → Settings → API tokens
- `GOOGLE_MAPS_API_KEY` — from Google Cloud Console
- `MAX_CONCURRENT_REQUESTS` — default 3
- `REQUEST_DELAY_SECONDS` — default 1.5
- `ENABLED_SOURCES` — comma-separated, default "google_maps"
- `LOG_LEVEL` — default INFO
- `CORS_ORIGINS` — comma-separated allowed origins
- `RAW_OUTPUT_DIR` — default "data/raw"

---

### 28. `.gitignore`

**What it is:** Git ignore rules for the repository.

**Key sections:**
- `.env` and `secrets/` — credentials never committed
- Python: `__pycache__/`, `.venv/`, `*.pyc`, `dist/`, `build/`
- Testing: `.pytest_cache/`, `.coverage`, `htmlcov/`
- Data: `data/raw/`, `data/processed/`, `*.csv`, `*.json` — raw scraped output can be
  large and is regeneratable
- Logs: `logs/*.log` but NOT `logs/.gitkeep` — directory tracked, files not
- IDE: `.vscode/`, `.idea/`, `.DS_Store`
- Alembic: `*.db`, `*.sqlite3` — local test databases not committed, but `database/migrations/`
  IS committed because it's the schema history

---

### 29. `README.md`

**What it is:** Complete project documentation covering architecture, quick start,
CLI usage, API reference, test running, folder structure, and the connection to FreightGuard.

**Key sections:**
- Architecture diagram showing the full pipeline
- Design principles listing (mirrors CWT/FreightGuard patterns)
- Quick Start (5 commands from clone to running)
- CLI usage with example commands including dry-run
- Full API endpoint reference with example query parameters
- Day-by-day progress tracker (Days 1–5 with status)
- Table showing how this repo feeds into FreightGuard

---

### 30. `logs/.gitkeep`

**What it is:** Empty file that forces git to track the `logs/` directory even though
it contains no committed files. Git doesn't track empty directories.

---

### 31. `workflows/.gitkeep`

**What it is:** Same purpose — forces git to track `workflows/` directory where n8n
workflow JSON exports will be saved for version control.

---

## DESIGN PATTERNS USED THROUGHOUT

Every pattern here was established in the CWT codebase and applied consistently:

**Single Source of Truth** — `scraper/config.py` is the only place scraper settings
are read. `database/models.py` is the only place the DB schema is defined. Score
thresholds are only in `scorer.py`. No value is defined in two places.

**Fail Fast** — `scraper_settings.validate()` raises `EnvironmentError` at startup if
API token is missing. You find out in 0.1 seconds, not 3 minutes into a scraping run.

**Idempotency** — Duplicate email check before every DB insert. Running the pipeline
twice on the same data produces the same result as running it once. The DB-level
`unique=True` on email is the final safety net.

**Async + Semaphore** — `ScraperEngine` uses `asyncio.gather` for concurrency and
`asyncio.Semaphore(max_concurrent_requests)` for rate limiting. Identical to CWT's
`asyncio.Semaphore(2)` for OpenRouter API calls.

**Exponential Backoff** — 3 retry attempts with 1s/2s/4s delays. On 429 (rate limited):
backs off. On other HTTP errors: fails immediately. Same pattern from CWT.

**Environment Variables for Secrets** — `os.getenv()` everywhere. No credentials in code.
`.env.example` is committed; `.env` is gitignored.

**Named Loggers** — Every module: `logger = logging.getLogger("leadgen.module_name")`.
Never `print()`. Configured once in `utils/logger.py`. Logs to console and file.

**Pydantic for External Data** — `LeadCreate` and `LeadResponse` in routes. If a caller
sends a bad type, Pydantic rejects it with a clear validation error before it reaches
the DB. SQLAlchemy models are for storage only.

**dataclass for Internal Config** — `ScraperConfig` uses `@dataclass`. Internal settings
don't need validation. Pydantic overhead not justified.

**Context Manager for DB Sessions** — `with get_db() as db:` — commits on success,
rolls back on exception, always closes. You cannot forget to release the session.

**Separation of HTTP and DB layers** — Pydantic schemas (`LeadCreate`, `LeadResponse`)
define the HTTP contract. SQLAlchemy `Lead` model defines the DB schema. They are
intentionally different classes even though they represent the same data.

**Multi-stage Docker build** — Builder stage compiles dependencies. Runtime stage copies
only the output. Final image ~150MB instead of 800MB+.

---

## WHAT IS NOT YET BUILT (Next Days)

- `scraper/sources/linkedin.py` — LinkedIn scraper (Day 4)
- Alembic migration initialization — `alembic init database/migrations` (Day 4)
- n8n workflows — JSON exports in `workflows/` directory (Day 5)
- `data/` directory with raw output from first real scrape run
- `.env` file (developer's local secrets — never in repo)

---

## HOW TO START THE SYSTEM

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/lead-gen-automation.git
cd lead-gen-automation

# Setup
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: add APIFY_API_TOKEN

# Start everything (PostgreSQL + API + n8n)
docker compose up --build

# Run the pipeline (separate terminal)
python main.py --source google_maps --query "logistics companies Pune" --limit 50

# Dry run first to preview
python main.py --source google_maps --query "logistics Mumbai" --dry-run

# Run tests (no Docker needed)
pytest tests/ -v
```

---

## API BASE URL

`http://localhost:8000`

- Swagger UI: `http://localhost:8000/docs`
- n8n: `http://localhost:5678`
- pgAdmin (dev profile): `http://localhost:5050`
