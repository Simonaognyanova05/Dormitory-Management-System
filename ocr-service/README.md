# Dormitory OCR Microservice

Developer: **Simona Ognyanova**

The OCR microservice runs independently from the FastAPI monolith. Its setup, configuration, and tests are kept in `ocr-service/`. See [OCR_TASKS.md](OCR_TASKS.md) for the implementation checklist.

## Current Status

The service implements `GET /health` and authenticated extraction at `POST /api/v1/ocr/process` for **`student_certificate`** and **`placement_order`**, and, read when the student asks, **`placement_form`** (`fullName`, `phone`, `permanentAddress`; FR-17) and **`address_registration`** (`city`, `addressLine`; FR-18), with PDF/JPG/PNG input. Medical documents remain excluded.

Node.js invokes Python for valid requests, receives prepared PNG pages, and validates their metadata and decoded content. Each request has an isolated child process, bounded output, a processing deadline, and cancellation on client disconnect. No temporary files are written by the HTTP pipeline.

GPT Vision schemas, prompts and semantic validators are selected independently per profile, with an explicitly selected mock mode. Successful requests return HTTP **200**: `completed` when all fields pass validation with no issues/warnings, or `partial` when manual attention is needed. Mock responses always carry `mock_result` and remain `partial`; they never represent actual recognition.

The HTTP adapter passed local fixture tests and live-provider evaluation on synthetic documents for the certificate and placement order profiles; see [EVALUATION.md](EVALUATION.md). The placement form and address registration profiles are covered by fixture tests and were checked by hand on synthetic documents.

The [API contract](OCR_API_CONTRACT.md) and [OpenAPI definition](openapi.json) describe the current service. See the [document profiles](DOCUMENT_PROFILES.md) for field rules and examples. The contract still needs confirmation from the team integrating the monolith.

Integrating FastAPI? Start with [Connect the FastAPI Monolith](#connect-the-fastapi-monolith).

## Run Locally

Requirements: **Node.js 20.9+** and npm. Use a current LTS release for a new Node.js installation. Python **3.10+** and its dependencies are required for valid OCR requests. Health and admission checks remain independent of Python/GPT credentials.

From the repository root in Windows PowerShell, enter the service directory first:

```powershell
Set-Location ocr-service
npm ci
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r python/requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Keep an existing `.env` instead of copying over it. In `.env`, set `PYTHON_COMMAND=.venv/Scripts/python.exe` on Windows and choose a nonempty `SERVICE_TOKEN`. On Linux/macOS, first enter `ocr-service/` and run `npm ci`; then use `python3 -m venv .venv`, `.venv/bin/python -m pip install -r python/requirements.txt`, `cp .env.example .env` on first setup, and `PYTHON_COMMAND=.venv/bin/python`.

Run `npm run check:python`, then `npm start`. The default address is **http://127.0.0.1:3000**. Stop the process with `Ctrl+C`; use `npm run dev` for automatic restarts while editing JavaScript. For the importable Postman walkthrough and handoff, see [DEMO.md](DEMO.md).

### Test with Postman

Create this request; no body or authentication is needed:

```http
GET http://127.0.0.1:3000/health
```

Expected HTTP **200**:

```json
{"status": "ok", "service": "dormitory-ocr"}
```

Alternatively, in PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:3000/health
```

Unknown routes return HTTP **404** with an `error.code` of `not_found`. The health check establishes process liveness only.

### Test the Pipeline with Postman (No API Cost)

1. Set a local shared token in `.env`, for example `SERVICE_TOKEN=your-local-service-token`.
2. Set `PYTHON_COMMAND=.venv/Scripts/python.exe` after installing the Python dependencies below, and set **`AI_PROVIDER=mock`** for this demonstration. Restart after changing `.env`.
3. Create `POST http://127.0.0.1:3000/api/v1/ocr/process`.
4. Add `Content-Type: application/json` and `X-Service-Token: your-local-service-token` headers.
5. Select **Body → raw → JSON** and paste this transport example:

```json
{
  "documentId": "test-doc-001",
  "documentType": "student_certificate",
  "file": {
    "mimeType": "image/png",
    "contentBase64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
  }
}
```

This is a valid **blank 1×1 PNG**, not a student document. Mock mode returns HTTP **200** and the following **fixed synthetic values**, independently of the image:

```json
{
  "documentId": "test-doc-001",
  "documentType": "student_certificate",
  "detectedDocumentType": "student_certificate",
  "status": "partial",
  "fields": {
    "fullName": "Иван Петров Иванов",
    "facultyNumber": "001234567",
    "specialty": "Компютърни системи и технологии",
    "yearOfStudy": 2
  },
  "fieldIssues": [],
  "warnings": ["mock_result"],
  "requiresManualReview": true
}
```

The response header is `X-OCR-AI-Provider: mock`. This confirms admission and real Python preparation succeeded, but the field values are simulated. A `503 processing_not_configured` at stage `preprocessing` means Python could not start; check its executable and dependencies.

### Real GPT Extraction

Set these values in `.env`, keeping your actual key in that local file:

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_IMAGE_DETAIL=high
OPENAI_TEMPERATURE=0
```

The model is a configurable starting example; it must support image inputs and strict JSON Schema via Chat Completions. Leave temperature empty for models that do not support it. Restart the server, use a **readable certificate** instead of the blank PNG, and prepare its JSON body using the PowerShell instructions in [OCR_API_CONTRACT.md](OCR_API_CONTRACT.md).

In real mode the service sends prepared images to OpenAI, which may incur API charges. If the key or model is missing, the service returns `503 provider_configuration_error` before starting Python. Successful responses carry `X-OCR-AI-Provider: openai`.

For a live check, use synthetic files and compare the four returned fields to the source. Full configuration, provider protocol and retry behavior are documented in [src/services/ai/README.md](src/services/ai/README.md).

### Field Normalization and Review Status

- Names and specialties use Unicode NFC, surrounding trim, and collapsed whitespace, without translation or spelling changes; up to 200 Unicode code points.
- Faculty numbers remain strings with leading zeros. The working rule is 5–12 Unicode letters or ASCII digits; internal separators are retained and flagged rather than silently removed.
- Study years must be integers from 1 to 6. The defensive field normalizer also accepts exact integer strings and ASCII Roman `I`–`VI`; it never infers a year from a semester or repairs an ambiguous value.
- Missing values become `null` with `missing`. Invalid candidates get `invalid_format`; type-correct candidates such as year `9` remain visible for correction. Model uncertainty is preserved separately as `uncertain`.
- `completed` means all automatic field checks passed, the detected type matches, and there are no issues/warnings. Missing/invalid/uncertain data, a type mismatch, or mock mode gives `partial` and `requiresManualReview: true`.

**A valid format is not proof of correct recognition.** Even a `completed` result still requires user confirmation against the original in the main application; this service does not approve applications. Field problems are returned as HTTP 200 partial data, allowing manual entry without another AI request.

See [DOCUMENT_PROFILES.md](DOCUMENT_PROFILES.md) for certificate rules and [PLACEMENT_ORDERS.md](PLACEMENT_ORDERS.md) for order dates/identifiers. Placement forms and address registrations use the shared rules in `src/validators/form-fields.js`: whitespace is tidied, phones need 7 to 15 digits, and lengths match the monolith's limits. Structural provider-schema errors still return `provider_bad_response`; defensive raw-value tests do not relax that schema.

### Placement Orders

Use **`documentType: "placement_order"`** on the same endpoint. Its field set is `orderNumber`, `orderDate`, `dormitory`, `room`. Valid order dates normalize to ISO; impossible dates are retained with review issues. Identifiers stay strings with leading zeros and original suffixes.

```powershell
.\.venv\Scripts\python.exe python/generate_order_demo.py
```

The generated Bulgarian PDF/PNG/JPG and expected values are in `tmp/order-demo/`. Follow **[PLACEMENT_ORDERS.md](PLACEMENT_ORDERS.md)** for a full Postman request, mock response, supported date formats and multi-student ambiguity handling. Mock mode has separate fixed order values and is always marked partial. Matching dormitory/room text to actual records remains the monolith's job.

### Common Errors

| Test change | Expected response |
| --- | --- |
| Leave the server's `SERVICE_TOKEN` empty | 503 `service_not_configured` |
| Omit the header or use a different token | 401 `unauthorized` |
| Break the JSON syntax | 400 `invalid_json` |
| Use `!!!!` as Base64 | 400 `invalid_base64` |
| Declare the example PNG as `image/jpeg` | 415 `unsupported_file` |
| Set `documentType` to `medical` or a not-yet-enabled type | 422 `unsupported_document_type` |
| Exceed the byte, pixel, or PDF page limits | 413 with the corresponding limit code |
| Configure an unavailable Python executable | 503 `processing_not_configured`, stage `preprocessing` |
| Python does not finish within the deadline | 504 `processing_timeout` |
| Use real mode with a missing AI key/model | 503 `provider_configuration_error` |
| The model finds no readable text | 422 `unreadable_document` |
| AI output is malformed after one retry | 502 `provider_bad_response` |

Medical/unsupported types are rejected before file decoding and inspection. Authentication runs before JSON body parsing. Requests use uncompressed UTF-8 JSON; image formats are checked against signatures, headers, and pixel decoding. PDF structure, encryption, and page counts are checked with `pdf-lib`. Image validation uses `sharp`, and the extraction adapter handles model-reported readability and type mismatch.

The automated tests use synthetic files and local provider responses. See [EVALUATION.md](EVALUATION.md) for the separate measurement with the real model.

### Python Environment

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r python/requirements.txt
```

After setup, set `PYTHON_COMMAND=.venv/Scripts/python.exe` in `.env` on Windows, or `PYTHON_COMMAND=.venv/bin/python` on Linux/macOS. Relative paths resolve from `ocr-service/` and are passed as one executable, even if the path contains spaces. Restart the server after changing it. See [python/README.md](python/README.md) for standalone usage.

Verify Node.js → Python independently of the HTTP service:

```powershell
npm run check:python
```

This sends the synthetic 1×1 PNG to the actual Python process and prints page dimensions/transforms without image data. It requires neither a service token nor a GPT key. The check uses the same `PYTHON_COMMAND` configuration as production.

Try preprocessing without real documents:

```powershell
.\.venv\Scripts\python.exe python/generate_demo_documents.py
.\.venv\Scripts\python.exe python/preprocess.py --input tmp/demo-inputs/certificate-tilted.png --output-dir tmp/preview-tilted | Out-Null
```

Compare `tmp/preview-tilted/page-001.png` with the synthetic input; inspect `manifest.json` for dimensions and applied transformations. Use a fresh output directory when repeating a run. More examples, including scanned PDFs, EXIF rotation, explicit `--rotate`, contrast, and optional denoising, are in [python/README.md](python/README.md).

Python checks:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s python/tests -v
```

### Configuration

The server loads `ocr-service/.env`; environment variables already set by the shell take precedence. `ocr-service/.env.example` is the shared template. Never print the complete configuration object, which contains credentials.

| Variable | Default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | HTTP bind address; deployment may use `0.0.0.0` |
| `PORT` | `3000` | HTTP port, 1–65535 |
| `SERVICE_TOKEN` | Empty | Required shared token for OCR requests; `/health` stays public |
| `PYTHON_COMMAND` | `python` | Python executable path, without command-line arguments |
| `AI_PROVIDER` | `openai` | `openai` for real extraction; explicit `mock` for fixed demonstration values |
| `OPENAI_API_KEY` | Empty | Required for real provider requests |
| `OPENAI_MODEL` | Empty | Vision-capable model to select before real extraction |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Provider base URL |
| `OPENAI_IMAGE_DETAIL` | `high` | `low`, `high`, `auto`, or model-specific `original` |
| `OPENAI_TEMPERATURE` | Omitted | Optional value 0–2; leave empty for incompatible models |
| `AI_MAX_OUTPUT_TOKENS` | `2048` | Provider completion token limit, 1–8192 |
| `AI_REQUEST_TIMEOUT_MS` | `20000` | Per-attempt cap; bounded by the remaining overall deadline |
| `MAX_AI_RESPONSE_BYTES` | `262144` | Streamed provider-response limit, up to 256 KiB |
| `MAX_FILE_BYTES` | `10485760` | Decoded-file limit; cannot exceed the draft contract's 10 MiB |
| `MAX_JSON_BODY_BYTES` | `14680064` | JSON body limit; must fit Base64 plus metadata |
| `MAX_PDF_PAGES` | `3` | PDF page limit; 1–3 |
| `MAX_IMAGE_PIXELS` | `20000000` | Decoded image area limit; 1–20,000,000 pixels |
| `PROCESSING_TIMEOUT_MS` | `40000` | Overall processing deadline; 1–40000 ms |
| `MAX_PREPROCESS_STDOUT_BYTES` | `67108864` | Maximum Python JSON output; 1–64 MiB |
| `MAX_PREPROCESS_STDERR_BYTES` | `65536` | Maximum Python diagnostics; 1–64 KiB; counted and discarded |

Request/file/page/pixel limits are enforced during admission and passed to Python. The processing deadline covers Python and the AI stage, including at most one provider retry; it is not reset after preprocessing. Python workers are terminated on cancellation/timeout/output overflow, with a 250 ms force-kill fallback. AI transport is aborted on timeout/disconnect. Images with multiple decoder-reported pages are unsupported. Missing service/AI credentials do not prevent `/health` from starting.

### Failure Handling and Manual Recovery

AI deadlines/cancellation also bound replacement transports that ignore abort signals; late responses and active body readers are discarded/cancelled. The pipeline rechecks its budget before starting each stage. Input-pipe failures stop stalled Python workers after a short structured-error grace.

Valid provider `Retry-After` hints are honored when they fit the budget, or returned as `error.details.retryAfterSeconds` and an HTTP `Retry-After` header when a retryable error is returned. There are still at most two provider attempts per service request. The worker in the monolith must additionally bound its own retries and retain the original for manual entry. The evaluation CLI stops a batch on an explicit positive provider cooldown.

See **[RELIABILITY.md](RELIABILITY.md)** for the failure matrix, budgets, retry scheduling and integration responsibilities. Real persisted-file/manual-entry verification needs the monolith/frontend and remains pending; the stateless microservice recovery contract is tested.

### Commands

| Command | Purpose |
| --- | --- |
| `npm start` | Start the HTTP service |
| `npm run dev` | Start with Node.js watch mode |
| `npm run check` | Check the JavaScript modules for syntax errors |
| `npm test` | Run admission, child-process and AI client tests with local/injected provider responses; no paid AI calls |
| `npm run test:python` | Run real Python integration tests, including the HTTP pipeline with explicit mock extraction |
| `npm run check:python` | Check the configured Python process and print a safe preparation summary |
| `npm run verify` | Run all automated checks, including the full HTTP pipeline with a local provider fixture |
| `npm run test:e2e` | Run only the full HTTP pipeline tests for both profiles |
| `npm run evaluate -- --dataset <file> --validate-only` | Validate a 10+ document dataset without provider calls |
| `npm run evaluate -- --dataset <file> --output-dir <new folder>` | Measure real-provider extraction and write JSON/Markdown reports |

For `test:python`, configure Python in `.env` or `PYTHON_COMMAND`; if neither is set, the tests detect a local `.venv` before falling back to `python`. Production and `check:python` use the configured command directly.

See [TESTING.md](TESTING.md) for setup and the scenario coverage matrix.

### Early Accuracy and Timing Evaluation

Generate 12 distinct Bulgarian synthetic certificates and their known field values:

```powershell
.\.venv\Scripts\python.exe python/generate_benchmark_dataset.py
npm run evaluate -- --dataset tmp/benchmark-certificates/dataset.json --validate-only
```

The corpus has clean/tilted/faded/noisy/reduced-resolution/EXIF image variants, text/scanned/two-page PDFs, and genuine missing-field controls. Validation checks all files and annotations without AI calls.

After configuring a real model/key, run:

```powershell
npm run evaluate -- --dataset tmp/benchmark-certificates/dataset.json --output-dir tmp/early-evaluation-001
```

This uses the actual admission/Python/AI/field-validation code sequentially and can incur provider charges. Mock mode/results are rejected for measurement. Reports compare returned values with ground truth and record per-field errors, preprocessing/AI/validation/overall times, median/p95, failures and coverage. A completed extraction is not automatically a correct value match.

For the mixed benchmark, generate with `python/generate_benchmark_dataset.py --mixed` and use `tmp/benchmark-mixed/dataset.json`. The recorded live run matched **118/120 fields**, with **30/30** synthetic documents processed within 15 seconds. See [EVALUATION.md](EVALUATION.md) for per-type results, reproducible commands, and timing boundaries.

### Project Structure

```text
src/
  server.js                    # Load .env, start HTTP, handle shutdown
  app.js                       # Assemble Express routes and middleware
  config/env.js                # Configuration defaults and validation
  routes/health.routes.js      # GET /health
  routes/ocr.routes.js         # Authenticated OCR admission route
  errors/api-error.js          # Safe API error envelope
  middleware/                  # Service authentication and error responses
  services/document-processing/ # Python → AI orchestration and shared deadline
  services/ai/                 # GPT client, strict schema, mock and response mapping
  validators/                  # Request/file/PNG/model-shape and per-profile field checks
  evaluation/                 # Dataset validation, scoring and measurement reports
scripts/
  check-python.js              # Actual Node.js → Python smoke check
  evaluate.js                  # Validation-only or real-provider evaluation CLI
  check-syntax.js              # Syntax checks for all Node.js source/tests
python/
  requirements.txt             # PyMuPDF, OpenCV headless, Pillow, NumPy
  preprocessing.py             # In-memory rendering and image preparation
  preprocess.py                # Standalone CLI/raw-stdin entry point
  generate_demo_documents.py   # Synthetic manual-test inputs
  generate_benchmark_dataset.py # 12 Bulgarian samples and canonical ground truth
  generate_order_demo.py       # Bulgarian order PDF/PNG/JPG and expected fields
  tests/test_preprocessing.py  # Rendering, geometry, quality and CLI checks
  README.md                    # Python setup and preprocessing boundary
examples/
  document-profile-cases.json   # Synthetic expected-result cases
tests/
  request-handling.test.js      # HTTP admission and rejected-input checks
  python-preprocessor.test.js  # Process failures, output validation, deadlines and cancellation
  python-integration.test.js   # Real Python and HTTP integration
  ai-extraction.test.js        # Provider protocol, errors, deadlines, mock and HTTP extraction
  reliability.test.js          # Cooldowns, independent deadlines, cleanup and recovery
  certificate-fields.test.js   # Golden certificate cases and semantic/Unicode/status checks
  placement-order.test.js      # Order profile/schema/date/status and HTTP checks
  evaluation.test.js           # Scoring, failure coverage, CLI reports and timing checks
  fixtures/encrypted-pdf.json   # Synthetic password-protected PDF
```

## Technology Baseline

| Technology | Responsibility |
| --- | --- |
| **Node.js** | Runs the OCR service, coordinates processing, and communicates with the AI provider. |
| **Express.js** | Exposes the REST API used by the FastAPI monolith and handles requests, service authentication, and responses. |
| **Python** | Runs document preprocessing as a child process started by Node.js through `child_process.spawn()`. |
| **PyMuPDF** | Opens PDFs and renders their pages as images, including scanned PDFs without selectable text. |
| **OpenCV** | Supports image preprocessing, including skew correction, contrast enhancement, and noise reduction where these improve extraction. |
| **Pillow** | Opens image files and supports orientation correction, resizing, and image format conversion. |
| **GPT Vision** | Refers to a vision-capable GPT model accessed through an API. It reads prepared images and extracts the fields specified by each document profile. The exact model is still to be selected. |

### Processing Flow

```text
FastAPI monolith
    │ Document and metadata
    ▼
Node.js / Express
    │ Start preprocessing with child_process.spawn()
    ▼
Python: PyMuPDF + OpenCV + Pillow
    │ Prepared page images
    ▼
Node.js: vision-capable GPT API request
    │ Structured extraction result
    ▼
Node.js: field validation and normalization
    │ JSON result with missing/uncertain fields flagged
    ▼
FastAPI monolith → React review and correction
```

### Why This Stack

- **Node.js and Express** implement the API and processing coordinator described in the detailed OCR specification.
- **Python** provides the document and image processing libraries needed before recognition. It is invoked by the Node.js service rather than deployed as a second OCR API.
- **A vision-capable GPT model** extracts document-specific fields from page images. The service adds its own document profiles, instructions, validation, normalization, and review flags.
- **A separate service** allows OCR to be developed and tested independently while the monolith retains application data and workflow responsibilities.

## Alignment with the Other Project Documents

The project documents describe different technology options. For this OCR branch, the detailed OCR technical specification is the working baseline:

| Topic | Other documentation | Baseline for this branch |
| --- | --- | --- |
| OCR engine | The general project proposal lists Node.js and Tesseract. | Use a vision-capable GPT model for extraction, as described in the detailed OCR specification. Tesseract is not part of the initial implementation baseline. |
| OCR API framework | The architecture document lists Python/FastAPI for the extraction microservice. | Use Node.js/Express for the OCR API and Python for preprocessing. FastAPI remains the main application's integration point. |
| Request contract | The architecture document proposes multipart uploads; the detailed OCR specification proposes Base64 in JSON. | The [draft contract](OCR_API_CONTRACT.md) uses Base64 in JSON; confirm it with the monolith developer before implementing request handling. |

These choices are recorded for development in this branch; they do not imply that the rest of the team has already approved changes to the shared architecture. The conflicting documents need to be aligned with the team.

## Document Scope

| Document | Extraction fields | Priority |
| --- | --- | --- |
| Student status certificate | Full name, faculty number, specialty, year of study | First implementation; required by the SRS |
| Placement order | Order number, date, dormitory, room | Required by the SRS |
| Placement form | Full name, phone, permanent address (working profile) | Optional, on request |
| Address registration application | Locality, address line (working profile) | Optional, on request |
| Medical document | No automatic extraction | Rejected by the OCR service; retained by the monolith for authorized review |

See [DOCUMENT_PROFILES.md](DOCUMENT_PROFILES.md) for field rules and how they differ from submission requirements. The [synthetic examples](examples/document-profile-cases.json) are fixtures for field-validation tests.

## Connect the FastAPI Monolith

### Configure the server-to-server connection

| Setting | Where to set it | Value |
| --- | --- | --- |
| `OCR_BASE_URL` | Monolith environment (suggested name) | `http://127.0.0.1:3000` when both apps run locally on the same host. For separate containers, use the OCR service's internal address, e.g. `http://ocr:3000`, if that is the service name. |
| `OCR_SERVICE_TOKEN` | Monolith environment (suggested name) | Same nonempty value as `SERVICE_TOKEN` in the OCR service's `.env`. |
| `HOST` | OCR service environment | `127.0.0.1` for local use; `0.0.0.0` if it must listen inside a container. Use the deployment's private network and HTTPS when crossing a network boundary. |

The OpenAI key is configured only on the OCR service. React calls the monolith; the browser does not need the OCR address, service token, or OpenAI key. Use `AI_PROVIDER=mock` for the first connection check. `GET /health` checks that the process is up, without a token or a provider call.

### Send the stored document

Call `POST /api/v1/ocr/process` from the worker after the monolith has saved the original. Send **JSON**, using `X-Service-Token` and standard padded Base64 (no `data:` prefix). Pass the stored document ID as `documentId` and use the file's actual MIME type: `application/pdf`, `image/jpeg`, or `image/png`. Default limits are 10 MiB decoded, 14 MiB for the JSON body, 3 PDF pages, and 20 million pixels for a source image.

| `documentType` | Fields in the response |
| --- | --- |
| `student_certificate` | `fullName`, `facultyNumber`, `specialty`, `yearOfStudy` |
| `placement_order` | `orderNumber`, `orderDate`, `dormitory`, `room` |

Use the identifiers in the table exactly. If the monolith uses `student_status_certificate`, map it to `student_certificate` at the HTTP boundary. Keep numbers such as `facultyNumber` and `room` as strings to preserve leading zeros. Medical documents should not be queued for OCR; placement forms and address registrations are queued only when the student asks.

Example worker call using an `httpx.AsyncClient` shared by the monolith:

```python
import base64
import os

import httpx


async def request_ocr(client: httpx.AsyncClient, document_id: str,
                      document_type: str, mime_type: str,
                      content: bytes) -> httpx.Response:
    base_url = os.environ["OCR_BASE_URL"].rstrip("/")
    return await client.post(
        f"{base_url}/api/v1/ocr/process",
        headers={"X-Service-Token": os.environ["OCR_SERVICE_TOKEN"]},
        json={
            "documentId": document_id,
            "documentType": document_type,
            "file": {
                "mimeType": mime_type,
                "contentBase64": base64.b64encode(content).decode("ascii"),
            },
        },
        timeout=httpx.Timeout(connect=5.0, write=45.0, read=45.0, pool=5.0),
    )
```

The OCR service's default processing deadline is 40 seconds after input validation. Allow at least 45 seconds for the response, plus upload time in the worker's overall budget.

### Handle the result in the monolith

1. **HTTP 200:** Read `status`, `fields`, `fieldIssues`, `warnings` and `requiresManualReview`. Check that `documentId` matches the job. Save fields as suggestions until the user confirms them. A `partial` result is usable: display the available values, highlight issues by `fieldIssues[].field`, and let the user fill missing values. If the detected type differs, keep the requested profile and show the warning. `completed` means the automatic checks passed; it does not replace confirmation.
2. **Mock result:** `warnings` includes `mock_result`, and the `X-OCR-AI-Provider` header is `mock`. These are demo values and should not be saved as extracted production data.
3. **Non-200 or connection failure:** For API errors, inspect `error.code` and `error.retryable`. Retry only eligible failures within the worker's bounded retry policy, honoring `Retry-After` or `error.details.retryAfterSeconds` when supplied. Handle `httpx.RequestError` separately, since there may be no response. Do not retry `partial` results automatically. On permanent failure or exhausted retries, retain the original and allow manual entry.

For a quick end-to-end check, run the certificate and placement-order requests from [DEMO.md](DEMO.md) in mock mode, then send one of those files from the monolith's worker and compare the response shape. The [full API contract](OCR_API_CONTRACT.md) lists all error codes and sample responses.

## Integration Responsibilities

- The **monolith** stores original documents, metadata, processing jobs, extraction results, and confirmed values. It controls user access and the application workflow.
- The **OCR service** prepares files, calls the vision model, validates extracted fields, and returns structured results. It has no direct PostgreSQL access and does not store originals permanently.
- The **React interface**, integrated with the monolith, allows users to review and correct proposed values. Valid field formats do not prove recognition accuracy; extracted values still require human confirmation.
- **Daniel's JEV service** evaluates motivational letters. Its evaluation contract is separate from this service's document extraction contract.

The teammate responsible for the main application owns FastAPI/React integration and its end-to-end acceptance checks. The [OCR handoff](OCR_TASKS.md#14-handoff-to-the-main-application-developer) lists the API contract, examples and setup instructions.

## Next Step

The final demo instructions and PR draft are in [DEMO.md](DEMO.md). The mixed accuracy/performance run is documented in [EVALUATION.md](EVALUATION.md).
