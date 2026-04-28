# Lead Gen Automation System

> Part of the 30-Day Financial Freedom Plan — Day 3
> Built by an AI Python Backend Automation Engineer.

An automated pipeline that scrapes business leads from Google Maps and LinkedIn,
cleans and scores them, stores them in PostgreSQL, and exposes a REST API
for n8n workflow automation (outreach, follow-ups, CRM sync).

---

## Architecture

```
[Scraper]      →  [Processor]   →  [Database]   →  [API]       →  [n8n]
google_maps        cleaner.py       PostgreSQL       FastAPI        outreach
linkedin           scorer.py        SQLAlchemy        /leads         webhooks
                   0-100 score      Lead model        CRUD
```

**Design principles (same as FreightGuard/CWT codebase):**
- Every module does ONE thing (Single Responsibility)
- Single source of truth: `scraper/config.py` for settings, `database/models.py` for data shape
- Fail fast: `scraper_settings.validate()` raises on startup if config is missing
- Idempotent inserts: duplicate emails are skipped, not errored
- Environment variables for all secrets — never hardcode
- Async + Semaphore for rate-limited scraping

---

## Quick Start

```bash
# 1. Clone and set up
git clone https://github.com/YOUR_USERNAME/lead-gen-automation.git
cd lead-gen-automation

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure secrets
cp .env.example .env
# Edit .env — add your APIFY_API_TOKEN

# 5. Start the full stack (API + PostgreSQL + n8n)
docker compose up --build

# 6. API is live at:
#    http://localhost:8000/docs     ← Swagger UI
#    http://localhost:5678          ← n8n workflows
#    http://localhost:5050          ← pgAdmin (run with --profile dev)
```

---

## Run the Pipeline (CLI)

```bash
# Scrape Google Maps + clean + score + store
python main.py --source google_maps --query "import companies Pune" --limit 50

# Dry run first — see what you'd get without writing to DB
python main.py --source google_maps --query "logistics Mumbai" --dry-run

# Debug mode — see every step
python main.py --source google_maps --query "manufacturing Surat" --log-level DEBUG
```

---

## API Endpoints

```
GET  /health                              → health check
GET  /api/v1/leads/                       → list all leads (filterable)
GET  /api/v1/leads/?min_score=70          → filter by quality score
GET  /api/v1/leads/?source=linkedin       → filter by source
GET  /api/v1/leads/?is_contacted=false    → uncontacted leads only
GET  /api/v1/leads/{id}                   → single lead
POST /api/v1/leads/                       → create lead (used by n8n)
PATCH /api/v1/leads/{id}/contacted        → mark as contacted
GET  /api/v1/leads/stats/summary          → dashboard stats
```

---

## Run Tests

```bash
pytest tests/ -v
```

Tests use in-memory SQLite — no Docker required.

---

## Folder Structure

```
lead-gen-automation/
├── scraper/
│   ├── engine.py          # async HTTP engine with semaphore + retry
│   ├── config.py          # all scraper settings from env vars
│   └── sources/
│       ├── google_maps.py # Apify-based Google Maps scraper
│       └── linkedin.py    # LinkedIn scraper (Day 4)
├── processor/
│   ├── cleaner.py         # normalize + validate raw scraped data
│   └── scorer.py          # 0-100 quality score for each lead
├── database/
│   ├── models.py          # SQLAlchemy Lead model
│   ├── connection.py      # engine, sessionmaker, context manager
│   └── MIGRATIONS_README.md
├── api/
│   ├── main.py            # FastAPI app, startup, CORS
│   └── routes/
│       └── leads.py       # CRUD routes for Lead
├── workflows/             # n8n workflow exports (.json) go here
├── tests/
│   ├── test_processor.py  # unit tests for cleaner + scorer
│   └── test_api.py        # integration tests for API routes
├── utils/
│   └── logger.py          # structured logging setup
├── main.py                # CLI pipeline runner
├── Dockerfile             # multi-stage production build
├── docker-compose.yml     # API + PostgreSQL + n8n + pgAdmin
├── requirements.txt
└── .env.example           # copy to .env, fill in secrets
```

---

## Connection to FreightGuard

This repo is the **lead acquisition engine** for FreightGuard.

| This repo does | FreightGuard does |
|---|---|
| Finds import/logistics companies | Audits their freight invoices |
| Scores leads by quality | Converts leads to paying customers |
| Feeds n8n outreach workflows | Runs the audit pipeline |

Day 4+: n8n workflow reads high-score leads from this API,
sends the LinkedIn outreach message from FreightGuard Section 4,
and marks leads as contacted via `PATCH /leads/{id}/contacted`.

---

## Day-by-Day Progress

| Day | Task | Status |
|-----|------|--------|
| 1 | CWT Logistics Agent (Hermes 7-agent pipeline) | ✅ Done |
| 2 | FreightGuard business playbook | ✅ Done |
| 3 | Lead Gen repo + folder structure + DB models | ✅ Done (today) |
| 4 | Google Maps scraper via Apify | 🔲 Next |
| 5 | n8n outreach workflow | 🔲 Next |
