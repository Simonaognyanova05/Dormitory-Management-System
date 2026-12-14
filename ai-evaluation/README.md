# Dormitory Evaluation Service

A small FastAPI service that accepts a Bulgarian motivational letter as a
text-based PDF, extracts its text, sends the text to Jev-1.13, and returns
five quality scores plus three provisional eligibility assessments.

## Files

- `main.py` — API implementation
- `requirements.txt` — Python dependencies
- `.env.example` — environment-variable template

## Requirements

- Python 3.10 or newer
- Visual Studio with the Python workload, or Visual Studio Code with the
  Microsoft Python extension
- A Jev API key

## Run in Visual Studio / VS Code

1. Open this folder as a project or workspace.
2. Create a virtual environment.
3. Open the integrated terminal.
4. Install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

5. Copy `.env.example` to `.env`.
6. Put your real API key in `.env`. Do not commit `.env` to Git.
7. Start the API:

   ```bash
   python -m uvicorn main:app --reload --port 8001
   ```

8. Open `http://127.0.0.1:8001/docs`.
9. Expand `POST /evaluate`, choose a PDF and click Execute.

Health check: `http://127.0.0.1:8001/health`

## Fixed eligibility conditions

1. The student's residence is outside Sofia.
2. Neither parent owns real estate in Sofia.
3. The student is currently enrolled at any university located in Sofia.
   The student does not have to attend the university operating the dormitory.

The letter alone cannot prove these facts. The result is an aid for
administrators and must be checked against official documents.

## Jev API

The service calls TypeSafe's official API, `POST https://api.typesafe.ai/v1/systemone`,
with a key from https://console.typesafe.ai/keys as a Bearer token (see
https://docs.typesafe.ai). Answers are read from `answers` in the reply.

Jev returns a score as the expected level index, 0 to 4 for the five levels sent,
so the service adds 1 to give 1-5.

## Limitations

- Scanned PDFs are not OCR-processed in this version.
- Maximum upload size: 10 MB.
- Maximum PDF length: 20 pages.
- Do not use the AI assessment as the sole basis for an admission decision.
