# Twiggy Genie — Backend Foundation (Step 1)

AI-powered food ordering platform backend built with FastAPI, SQLAlchemy 2.0, Alembic, and Supabase PostgreSQL.

## Prerequisites
- Python 3.11+ (3.12+ recommended)
- A Supabase project (PostgreSQL)

## Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configure Supabase
1. Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. In Supabase Dashboard → **Project Settings** → **Database** → **Connection string (URI)**, copy your PostgreSQL URI and set `DATABASE_URL` in `backend/.env` with your actual password.

## Run Migrations & Seed Data

```powershell
# Generate initial migration (if not already generated)
alembic revision --autogenerate -m "initial database schema"

# Apply migrations to Supabase PostgreSQL
alembic upgrade head

# Seed 120 restaurants and 3,000 dishes (idempotent)
python scripts/seed_data.py
```

## Run Tests & Server

```powershell
# Run offline dataset validation tests
pytest

# Start FastAPI server
uvicorn app.main:app --reload
```

Health endpoints:
- `GET /health` — Application liveness
- `GET /health/db` — Live Supabase PostgreSQL connectivity check

## Test Token & Remote MCP (`/mcp`)

### 1. Get a Test Bearer Token (`POST /api/eval/token`)
Start the backend (`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`) and request a fresh evaluation user token:

```powershell
(Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/eval/token" -ContentType "application/json" -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}').token
```

Supported `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`.

### 2. Connect to the MCP Server (`/mcp`)
- **Transport**: Streamable HTTP
- **URL**: `http://127.0.0.1:8000/mcp`
- **Header**: `Authorization: Bearer <token>`
- **Tools**: `search_restaurants` (supports `dish_query`), `get_menu`, `add_to_cart`, `clear_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `get_order_timeline`, `cancel_order`, `get_weather`

## Evaluations (M6)
See [EVALUATION_README.md](EVALUATION_README.md) and the latest real run report at [evaluation_reports/latest_report.md](evaluation_reports/latest_report.md).
