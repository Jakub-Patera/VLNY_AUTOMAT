# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**VLNY AUTOMAT** is a Czech-language podcast transcription and analysis automation system. It monitors a Contember CMS for new video files, converts them to audio, transcribes via Deepgram, analyzes via Gemini AI, and stores results in SQLite with full-text search.

## Development Commands

```bash
# Setup
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Run development server
python -m backend.main

# Seed database from JSON exports
python -m backend.seed

# Docker deployment
docker compose up -d --build
docker compose down && docker compose up -d --build
docker compose logs -f
```

No test suite or linting configuration exists in this project.

## Architecture

### Backend (FastAPI + SQLite)

Entry point: `backend/main.py` — runs on startup, initializes DB, starts background automation loop.

**Automation loop** (runs every 5 min via background thread):
1. Queries Contember GraphQL (`contember_client.py`) for episodes with "Final" category
2. Downloads MP4/MOV files
3. Converts to MP3 (`converter.py` via MoviePy)
4. Transcribes (`transcriber.py` via Deepgram nova-2, Czech language)
5. Analyzes (`analyzer.py` via Gemini with model fallback chain)
6. Stores in SQLite + exports JSON to `/exports/`
7. 30s delay between files for rate limiting

**Gemini fallback chain** in `analyzer.py`: tries `gemini-1.5-flash` → `gemini-1.5-pro` → `gemini-2.0-flash` variants with exponential backoff (20s/40s/60s) on 429 errors.

**Database** (`backend/database.py`):
- `episodes` table stores full JSON analysis as a JSON blob in `json_data` column
- `episodes_fts` (FTS5) indexes: title, summary, highlights, transcript, keywords
- On startup, `migrate_json_to_db()` imports any JSON files from `/exports/` not yet in DB
- FTS sync requires delete + re-insert (no partial update)

**Auth** (`backend/auth.py`): JWT (7-day expiry), bcrypt passwords, default `admin/admin` overrideable via env.

### Frontend (Vanilla JS)

Single-page app at `frontend/`. Three tabs: Dashboard (keyword cloud + FTS), Archive (episode list), Upload (manual transcription). JWT token stored in localStorage; `authenticatedFetch()` injects Bearer header on all API calls.

### Key API Endpoints

```
POST /token                 # Login (OAuth2 form)
POST /transcribe            # Upload file → Deepgram transcript
POST /analyze               # Transcript → Gemini analysis JSON
GET  /automation/list       # Processed episodes list
GET  /automation/detail     # Full episode JSON by filename
GET  /stats/global          # Top 20 keywords
POST /search                # FTS query
```

### Gemini Analysis Output Format

```json
{
  "summary": "string",
  "highlights": [{"title": "...", "perex": "..."}],  // exactly 3
  "chapters": [{"title": "...", "start_time": "HH:MM:SS"}],
  "keywords": ["string"]
}
```

### Transcript Format

Deepgram returns word-level timestamps; `transcriber.py` chunks into ~15-word lines with `[HH:MM:SS]` timestamps. The simplified format is what Gemini receives for analysis.

## Environment Variables

```
DEEPGRAM_API_KEY       # Required: speech-to-text
GEMINI_API_KEY         # Required: AI analysis
CONTEMBER_URL          # Required: GraphQL endpoint for automation
CONTEMBER_TOKEN        # Required: GraphQL auth token
OPENAI_API_KEY         # Not currently used
ADMIN_USERNAME         # Default: admin
ADMIN_PASSWORD         # Default: admin
SECRET_KEY             # JWT signing key
DB_PATH                # Default: /app/data/automation.db
```

Copy `.env.example` to `.env` and fill in real values. The `.env.example` contains placeholder keys.

## Key Conventions

- All content and prompts are in **Czech** — Deepgram uses `language: "cs"`, Gemini prompts request Czech output
- Long-running tasks (download, conversion, transcription) use `loop.run_in_executor(None, ...)` to avoid blocking the async event loop
- Files are cleaned up in `finally` blocks after processing
- The `exports/` directory serves as a legacy backup layer; the DB is the source of truth after migration
- CORS is open (`*`) — intentional for internal network deployment on Raspberry Pi

## Category System

Six fixed categories are defined as `VLNY_CATEGORIES` constant in `backend/main.py` and seeded into the `categories` DB table on every startup (idempotent). Each episode carries:
- `category_primary` — one slug (e.g. `"politika"`)
- `category_secondary` — list of 1–2 slugs

**Slugs:** `politika`, `byznys`, `lifestyle`, `sport`, `zabava`, `media`

**How categories are assigned:**
1. **Automatically** — Gemini receives category definitions in the prompt and returns `category_primary` + `category_secondary` inside the analysis JSON. This happens in both the automation loop and the manual `/analyze` endpoint.
2. **Manually** — `PATCH /episodes/{filename}/categories` updates DB columns and syncs into `json_data` blob.

**DB columns added to `episodes` table:** `category_primary TEXT`, `category_secondary_1 TEXT`, `category_secondary_2 TEXT`. Migration is safe — uses `PRAGMA table_info` to check before `ALTER TABLE`.

**Key API endpoints:**
```
GET  /categories                        # List all 6 categories
PATCH /episodes/{filename}/categories   # Manual override {category_primary, category_secondary: [...]}
GET  /automation/list?category=byznys   # Filter archive by category slug
```

**Frontend:**
- Archive tab: colored filter chips above the list; category badges on each episode row
- Detail modal: badges shown with inline editor (dropdowns) to manually override
- Search results: badges shown per result

**Extension point for Contember routing:** `contember_client.py` filters by category name containing `"Final"` — this remains the extension point for routing different content types to different processing pipelines.
