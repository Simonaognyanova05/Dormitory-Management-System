# Dormitory Management System

Web system for applying to and running student dormitories (TU Sofia, Software Technologies).
Each part lives in its own folder and runs as its own process:

| Folder | What it is | Stack | Default address |
|---|---|---|---|
| [`monolith/`](monolith/README.md) | Backend: accounts, applications, documents, dormitories, placements; owns the database | Python, FastAPI, PostgreSQL (Supabase) | http://localhost:8000 |
| [`web/`](web/README.md) | Browser client for students and administrators | React, TypeScript, Vite | http://localhost:5173 |
| [`ocr-service/`](ocr-service/README.md) | Reads certificates and placement orders for the monolith | Node.js, Express, Python | http://127.0.0.1:3000 |

The web client talks only to the monolith. The monolith's document worker calls the OCR
service over HTTP (`POST /api/v1/ocr/process`, see the [API contract](ocr-service/OCR_API_CONTRACT.md)
and the [Postman demo](ocr-service/DEMO.md)).

## Run locally

Each folder's README has the details. In short, in separate terminals:

1. OCR service, in `ocr-service/`: see [Run Locally](ocr-service/README.md#run-locally)
   (`AI_PROVIDER=mock` needs no AI key).
2. Monolith, in `monolith/`: `uvicorn app.main:app --reload`, and the document worker
   `python -m app.modules.documents.worker`. Use the same token in the monolith's
   `OCR_SERVICE_TOKEN` and the OCR service's `SERVICE_TOKEN`.
3. Web client, in `web/`: `npm run dev`, then open http://localhost:5173.

## Project documentation

- [Software requirements](<Спецификация на софтуерните изисквания.docx>)
- [Architecture](<Архитектурен проект.docx>)
