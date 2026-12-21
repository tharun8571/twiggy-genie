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
