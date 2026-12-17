# Dormitory Management System

Web system for applying to and running student dormitories (TU Sofia, Software Technologies).
Each part lives in its own folder and runs as its own process:

| Folder | What it is | Stack | Default address |
|---|---|---|---|
| [`monolith/`](monolith/README.md) | Backend: accounts, applications, documents, dormitories, placements; owns the database | Python, FastAPI, PostgreSQL (Supabase) | http://localhost:8000 |
| [`web/`](web/README.md) | Browser client for students and administrators | React, TypeScript, Vite | http://localhost:5173 |
| [`ocr-service/`](ocr-service/README.md) | Reads certificates and placement orders for the monolith | Node.js, Express, Python | http://127.0.0.1:3000 |
| [`ai-evaluation/`](ai-evaluation/README.md) | Scores motivational letters for administrators | Python, FastAPI | http://127.0.0.1:8001 |

The web client talks only to the monolith. The monolith's document worker calls the OCR
service over HTTP (`POST /api/v1/ocr/process`, see the [API contract](ocr-service/OCR_API_CONTRACT.md)
and the [Postman demo](ocr-service/DEMO.md)), and sends motivational letters to the AI
evaluation service (`POST /evaluate`).

## Run locally

Each folder's README has the details. In short, in separate terminals:

1. OCR service, in `ocr-service/`: see [Run Locally](ocr-service/README.md#run-locally).
2. AI evaluation service, in `ai-evaluation/`: see its [README](ai-evaluation/README.md), started on port 8001.
3. Monolith, in `monolith/`: `uvicorn app.main:app --reload`, and the document worker
   `python -m app.modules.documents.worker`. Use the same token in the monolith's
   `OCR_SERVICE_TOKEN` and the OCR service's `SERVICE_TOKEN`.
4. Web client, in `web/`: `npm run dev`, then open http://localhost:5173.

## Run with Docker

The whole system on one machine. It needs
[Docker Desktop](https://www.docker.com/products/docker-desktop/) and the three `.env` files the
services already use: `monolith/.env`, `ocr-service/.env` and `ai-evaluation/.env` (copy each
`.env.example`). Their keys and tokens are used as they are. Compose replaces only the addresses, paths
and database settings that fit local development (see `docker-compose.yml`).

Check two things in those files:

- `OCR_SERVICE_TOKEN` in `monolith/.env` matches `SERVICE_TOKEN` in `ocr-service/.env`, and
  `AI_EVALUATION_TOKEN` matches `SERVICE_TOKEN` in `ai-evaluation/.env`.
- `ocr-service/.env` has `AI_PROVIDER=openai` with `OPENAI_API_KEY` and `OPENAI_MODEL`, and
  `ai-evaluation/.env` has `JEV_API_KEY`. The containers call OpenAI and TypeSafe, which needs internet
  and uses credits.

Start everything (the first build downloads the base images and takes a few minutes):

```powershell
docker compose up --build -d
```

The `migrate` step creates the database schema before the API and the worker start. Open
http://localhost (another port: set `WEB_PORT`, e.g. `$env:WEB_PORT=8080` before `up`). Only the web
container is reachable from outside; the API, the worker, the OCR and AI services and the database
talk on Compose's own network.

Fill the new database with demo data (prints the admin's email; every mock account gets this password):

```powershell
docker compose run --rm api python -m app.seed --password "choose-a-password"
```

Everyday commands:

| Command | What it does |
|---|---|
| `docker compose ps` | Which containers run |
| `docker compose logs -f worker` | Follow a service's log (`api`, `worker`, `ocr`, `ai-evaluation`, `web`) |
| `docker compose up --build -d` | Rebuild and restart after a code change |
| `docker compose down` | Stop everything; the database and uploaded files are kept |
| `docker compose down -v` | Stop and delete the database and uploaded files, for a clean start |

The cookie is sent over plain http (`COOKIE_SECURE=false`), which is fine on this machine. To open the
site from other devices, serve it over HTTPS and set `COOKIE_SECURE` to `true`.

## Project documentation

- [Software requirements](<Спецификация на софтуерните изисквания.docx>)
- [Architecture](<Архитектурен проект.docx>)
