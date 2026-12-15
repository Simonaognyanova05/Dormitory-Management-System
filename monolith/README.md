# Dormitory Management System — Monolith

FastAPI backend for the dormitory administration web system. Everything below runs from
this `monolith/` folder.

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
  common/          error format, pagination, model helpers
  integrations/    HTTP clients for the other services
    ocr.py           OCR service (../ocr-service)
    ai_evaluation.py motivational letter evaluation (../ai-evaluation)
  modules/
    identity/      registration, login, sessions, roles
    applications/  application lifecycle and history
    documents/     uploads, storage, access checks
    extraction/    OCR / letter evaluation jobs and their results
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
| OCR | http://127.0.0.1:3000 | `POST /api/v1/ocr/process` (JSON, Base64 file) | `X-Service-Token` |
| AI evaluation | http://localhost:8001 | `POST /evaluate` (multipart PDF) | none |

Run the AI evaluation service on port 8001, because this app uses 8000.

## Setup

```powershell
cd monolith
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env   # then fill in DATABASE_URL from Supabase and SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

Uploaded certificates and placement orders are read by the OCR service (see [../ocr-service](../ocr-service/README.md); `AI_PROVIDER=mock` needs no AI key). Start it, set the same token in `OCR_SERVICE_TOKEN` here and `SERVICE_TOKEN` there. Motivational letters are scored by the AI evaluation service (see [../ai-evaluation](../ai-evaluation/README.md)); its token goes in `AI_EVALUATION_TOKEN` here and `SERVICE_TOKEN` there. Run the worker next to the web process:

```powershell
python -m app.modules.documents.worker
```

API docs: http://localhost:8000/docs

For the web client, see [../web/README.md](../web/README.md).

## Mock data

For demos, fill the database with 100 mock students, applications in every status, three
dormitories with rooms on several floors, and placements:

```powershell
python -m app.seed --password <password for every mock account>
python -m app.seed --clear
```

Mock accounts are `admin@seed.example.com` and `student01@seed.example.com` to `student100@...`;
mock dormitories end in "(демо)". Each run first removes the earlier mock data, and only that.

## Tests

```powershell
pytest
```
