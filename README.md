# Dormitory Management System — Monolith

FastAPI backend for the dormitory administration web system. Its design is described in
«Архитектурен проект.docx» on the `dev` branch.

## Stack

- Python 3.12, FastAPI, Uvicorn
- SQLAlchemy 2 (sync) + psycopg 3, Alembic
- PostgreSQL hosted on **Supabase**, used as a plain database.
  Tables live in the `dorm` schema, which Supabase's Data API does not expose.
  Auth is the app's own (server-side sessions), not Supabase Auth.

## Layout

```
app/
  main.py          FastAPI app, routers, error handlers, /health
  config.py        settings from environment / .env
  db.py            engine, Base (schema "dorm"), get_db dependency
  models.py        imports all models for Alembic
  cli.py           management commands (python -m app.cli seed)
  worker.py        extraction worker (python -m app.worker)
  common/          error format, pagination
  integrations/    HTTP clients for the other services
    ocr.py           OCR service (ocr-microservice branch)
    ai_evaluation.py motivational letter evaluation (AI-evaluation-of-motivational-letters branch)
  modules/
    identity/      registration, login, sessions, roles
    applications/  application lifecycle and history
    documents/     uploads, storage, access checks
    extraction/    extraction attempts, fields, worker, extractor client
    dormitories/   dormitories, rooms, placements
    notifications/ notifications
    reports/       read-only reports
migrations/        Alembic
tests/
```

Each module follows `router → service → repository`, with `models.py` and `schemas.py`.
Modules call each other only through `service.py`.

## Other services

The monolith owns the data and business logic. It calls two services over HTTP:

| Service | Default URL | Endpoint | Auth |
|---|---|---|---|
| OCR | http://localhost:3000 | `POST /api/v1/ocr/process` (JSON, Base64 file) | `X-Service-Token` |
| AI evaluation | http://localhost:8001 | `POST /evaluate` (multipart PDF) | none |

Run the AI evaluation service on port 8001, because this app uses 8000.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env   # then fill in DATABASE_URL from Supabase and SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

## Tests

```powershell
pytest
```
