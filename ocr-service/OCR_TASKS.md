# OCR Microservice Tasks — Simona Ognyanova

This checklist describes the steps for developing the student dormitory OCR microservice. Follow them in order and mark completed items with `[x]`.

**First working version:** extract data from a student status certificate.
**Required scope under the Software Requirements Specification (SRS):** student status certificates and placement orders.
**Optional scope:** placement forms and address registration applications.

## What I Am Building

The detailed OCR technical specification describes the following flow:

```text
FastAPI monolith
    → Node.js / Express API
    → Python: document preprocessing
    → Node.js: GPT Vision request
    → validated fields in JSON
    → FastAPI monolith
    → React: user review and correction
```

My service receives a document from the monolith, prepares it, extracts its fields, and returns the result. The monolith stores originals and results and manages user access and processing jobs. The human review interface is integrated with the teammate responsible for forms and the administration panel. JEV evaluation of motivational letters is Daniel's separate task.

## Stage 1. Agree on the Contract

### 1. Confirm the Technology Stack

- [ ] Agree with the team on **Node.js + Express**, **Python + PyMuPDF/OpenCV/Pillow**, and **GPT Vision**, as described in the detailed OCR specification.
- [ ] Resolve the differences with the general project proposal, which lists Tesseract, and the architecture `.docx`, which lists FastAPI for the OCR service.
- [x] Document the technology baseline and pending team confirmation in the microservice [README](README.md).

**Current baseline:** Node.js/Express + Python preprocessing + a vision-capable GPT model. The README records the differences between the source documents. Team-wide confirmation is still pending, so the first two items remain open.

**Done when:** there is one agreed technology stack for implementation.

### 2. Agree on the API with the Monolith Developer

- [ ] Confirm `POST /api/v1/ocr/process` and JSON with Base64, as proposed in the OCR specification. Resolve the difference with the multipart contract in the architecture document.
- [x] Describe the input fields: `documentId`, `documentType`, `file.mimeType`, and `file.contentBase64`.
- [x] Specify a proposed `documentId` format that accepts opaque strings, including `doc-123` and UUIDs.
- [x] Describe the output: `documentId`, `status`, `fields`, and `requiresManualReview`, including how individual fields requiring review are identified.
- [x] Propose consistent document type and field names, with explicit mapping from the architecture's names.
- [x] Document the proposed error format, HTTP status codes, and retryable errors.
- [x] Document proposed file size and page limits. **10 MiB and 3 pages still need confirmation with the monolith developer.**
- [ ] Obtain the monolith developer's acceptance of identifiers, naming, responses, errors, limits, and time budgets.

**Deliverables:** [OCR_API_CONTRACT.md](OCR_API_CONTRACT.md) and [openapi.json](openapi.json). Contract design is documented; team acceptance remains pending. The OpenAPI file can be imported into Postman. The service implements `/health` and OCR request/file admission; actual preprocessing and extraction are pending.

**Done when:** both sides accept examples of a request, a successful response, a partial result, and an error.

### 3. Define Document Profiles

- [x] For student status certificates: define full name, faculty number, specialty, and year of study, including types, normalization, and validation rules.
- [x] For placement orders: define order number, date, dormitory, and room, including types, normalization, and validation rules.
- [ ] Clarify with the team which fields are required by the form and which may be absent from the document.
- [x] Define the medical document type as excluded from automatic processing.
- [x] Prepare synthetic examples with expected values for the first document type, including complete, missing, invalid, and uncertain results.

**Deliverables:** [DOCUMENT_PROFILES.md](DOCUMENT_PROFILES.md) and [examples/document-profile-cases.json](examples/document-profile-cases.json). All response keys are required, but missing source values become `null` with issues. Application submission requirements, institution-specific assumptions, and optional profile fields still need team confirmation. These examples are not PDF/image fixtures or measured OCR results.

**Done when:** field names, data types, and validation rules are defined for each required document type.

## Stage 2. Minimal Service Skeleton

### 4. Create the Project Structure and Configuration

- [x] Initialize the Node.js project and add Express, with a dependency lockfile for reproducible installs.
- [x] Separate app/server setup, configuration, routes, and middleware; reserve document-processing, AI-client, and validation layers for the subsequent tasks.
- [x] Create a directory for Python scripts and a Python dependency file.
- [x] Add `.gitignore` entries for `.env`, `node_modules`, the Python environment, and temporary files.
- [x] Add `.env.example` with the service token, GPT API key, model, port, Python command, and file limits.
- [x] Add startup commands and `GET /health` without calling GPT.

**Deliverables:** `package.json`, `package-lock.json`, `src/`, `python/requirements.txt`, `.env.example`, `.gitignore`, and startup/Postman instructions in [README.md](README.md). Node.js/Python dependencies were installed, JavaScript syntax and configuration were checked, and a live HTTP request confirmed that `/health` returns the OpenAPI response without AI credentials. The extraction pipeline follows in later tasks.

**Done when:** the service starts locally and the health check returns a successful response.

### 5. Implement Authenticated Request Handling

- [x] Check the service token before JSON parsing or file processing.
- [x] Validate the exact UTF-8 JSON structure, identifier, MIME type, and enabled document type.
- [x] Validate canonical Base64 and actual PDF/JPG/PNG contents, including corrupt files and encrypted PDFs.
- [x] Limit JSON/decoded bytes, PDF pages, and image pixels, accounting for Base64 overhead.
- [x] Reject medical and unsupported document types **before file decoding, Python processing, or any GPT request**.
- [x] Return the documented error envelope for invalid requests without exposing file contents or credentials.

**Deliverables:** authenticated `POST /api/v1/ocr/process`, request/file validators, safe errors, and admission tests with generated/encrypted files. Certificates and placement orders are enabled with separate field sets; medical/optional types remain excluded. Mock values are explicitly labeled. See [README.md](README.md) for Postman setup.

**Done when:** valid requests are accepted, while invalid or unauthorized requests do not reach processing.

## Stage 3. Python Preprocessing

### 6. Implement File Preparation

- [x] Open PDFs with PyMuPDF and check the page count before rendering.
- [x] Convert pages to ordered images, including scanned PDFs without selectable text.
- [x] Support JPG/PNG input directly and flatten transparency onto white.
- [x] Apply EXIF/PDF orientation, explicit right-angle rotation, and conservative automatic small-angle deskew.
- [x] Add bounded resizing, conditional luminance enhancement, and opt-in noise reduction; compare synthetic geometry, contrast, noise, and clean pixels before/after processing.
- [x] Handle corrupt files, password-protected PDFs, and byte/page/pixel limits.

**Deliverables:** [python/preprocessing.py](python/preprocessing.py), [python/preprocess.py](python/preprocess.py), [demo generator](python/generate_demo_documents.py), and [21 Python tests](python/tests/test_preprocessing.py). Eight generated demo files also passed standalone CLI/preview checks. See [python/README.md](python/README.md) for commands and protocol. Python preparation itself does not extract text or measure OCR accuracy; tasks 7–8 connect it to HTTP and the vision client.

**Done when:** supported files are converted into readable images with predictable dimensions.

### 7. Connect Node.js and Python

- [x] Start the script using `child_process.spawn()` with separate arguments, without constructing a shell command from user input.
- [x] Pass original bytes through stdin and validate the JSON/PNG result from stdout.
- [x] Bound stdout/stderr separately and discard diagnostic contents.
- [x] Handle startup failures, nonzero exit codes, malformed output, invalid page data and incomplete stdin delivery.
- [x] Enforce the processing deadline, terminate stalled processes, and cancel workers when an HTTP client disconnects.
- [x] Keep production processing in memory with one isolated child per request; no temporary files need cleanup.

**Deliverables:** [Python adapter](src/services/document-processing/python-preprocessor.js), [prepared-output validator](src/validators/prepared-document.js), pipeline wiring, and `npm run check:python`. Its lifecycle/concurrency tests cover simultaneous documents and live HTTP processing. Prepared images now continue to the vision client added in task 8.

**Done when:** an API request receives prepared images, and concurrent requests do not mix their files.

## Stage 4. First Complete Document Type — Student Status Certificate

### 8. Integrate GPT Vision

- [x] Create an AI client with a configurable key and vision-capable model.
- [x] Send the prepared images with specific instructions for the certificate's four fields.
- [x] Require strict JSON Schema output and independently check its structure at runtime.
- [x] Instruct the model to return `null` for missing values rather than inventing information.
- [x] Instruct the model to treat document content as data rather than instructions.
- [x] Add an explicitly selected mock client with fixed synthetic data, a response header and a `mock_result` warning; never use it as an error fallback.
- [x] Verify one readable certificate through a real configured provider and compare returned fields with known source values. All four fields matched on the synthetic fill; the blank control returned four nulls. See [EVALUATION.md](EVALUATION.md).

**Deliverables:** [AI client layer](src/services/ai/README.md), strict schema/prompt, OpenAI HTTP adapter, response mapping and shared-budget retries/cancellation. Automated tests use local fixtures or mock mode; live results are in [EVALUATION.md](EVALUATION.md).

**Done when:** a real provider returns extracted values from a sample certificate.

### 9. Validate Fields and Return the Result

- [x] Accept only own certificate-profile keys and check candidate types after the independent provider-schema check.
- [x] Preserve string faculty numbers, leading zeros, alphabet and case; never guess lost digits or replace lookalike characters.
- [x] Normalize NFC/whitespace and validate the working faculty-number, text-length and 1–6 study-year rules.
- [x] Flag missing, invalid and uncertain fields; retain type-correct invalid candidates and classify completed/partial results consistently.
- [x] Keep format validity separate from recognition accuracy; return no invented confidence score and require human confirmation in the monolith.
- [x] Return useful partial results and null values for manual entry; mock results always remain partial with `mock_result`.

**Deliverables:** [certificate-fields.js](src/validators/certificate-fields.js), response classification and certificate regression coverage. Task 12 adds independent placement-order semantics using shared iteration/issue handling.

**Done when:** a certificate completes the entire flow and the API returns a JSON result that can be reviewed against the original.

### 10. Check Performance and Quality Early

- [x] Generate and validate a 12-document Bulgarian synthetic corpus with distinct known fields, varied formats/quality and absent-field controls.
- [x] Implement independent, documented field comparison and JSON/Markdown reports with failures and incomplete coverage retained.
- [x] Instrument admission, Python preparation, AI attempts/retries, field validation and total processing time; report median and p95.
- [x] Extract at least 10 synthetic certificates through a real configured provider and save the initial report (15 in the mixed baseline).
- [x] Review observed mismatches and timing results and rerun after targeted prompt changes.

**Deliverables:** [EVALUATION.md](EVALUATION.md), [benchmark generator](python/generate_benchmark_dataset.py), [manifest schema](examples/benchmark-manifest.schema.json), and `npm run evaluate`. Certificate accuracy went from **55/60** to **59/60** on the same 15-document subset with the real provider.

**Done when:** initial measurements are available and the errors requiring improvement are identified.

## Stage 5. Reliability and the Second Required Document Type

### 11. Handle Failures and Execution Deadlines

- [x] Handle timeouts, network errors, rate limits and provider failures, including transports/readers that do not automatically obey abort signals.
- [x] Handle invalid/incomplete AI JSON, unreadable documents, late responses and Python stream/delivery failures without invented successes.
- [x] Bound internal retries to suitable errors and honor valid `Retry-After` hints without exceeding the shared budget.
- [x] Check the overall deadline/cancellation at stage boundaries; document a 45-second-plus-upload caller response window and separate bounded worker retries.
- [x] Return safe fixed error messages and sanitized numeric retry metadata without provider bodies, image data or credentials.
- [x] Verify stateless API recovery with unchanged caller-owned bytes/document ID, and document source-retention/manual-entry responsibilities.

**Deliverables:** [RELIABILITY.md](RELIABILITY.md), explicit AI deadline/cancellation races and body cleanup, retry-hint handling, faster stalled-input termination, phase-boundary checks and reliability tests. The evaluation runner also stops on an explicit provider cooldown. The main application developer owns monolith and manual-entry acceptance checks.

**Done when:** failures leave no stalled processes or temporary files and produce predictable API responses.

### 12. Add Placement Orders

- [x] Enable `placement_order` with its own strict schema, prompt, mock values and selected-profile runtime checks.
- [x] Normalize valid ISO/day-first Gregorian dates to `YYYY-MM-DD`; preserve impossible/unsupported dates with `invalid_format` instead of guessing or rolling them forward.
- [x] Preserve string identifiers, prefixes, punctuation, leading zeros and original suffix alphabets; do not coerce numeric room/order IDs.
- [x] Return partial/missing/uncertain results and preserve model flags for ambiguous multi-student tables, without switching profiles or choosing database IDs.
- [x] Provide generated Bulgarian PDF/PNG/JPG examples, expected values and Postman instructions in [PLACEMENT_ORDERS.md](PLACEMENT_ORDERS.md).
- [x] Document that record matching, capacity checks and placement writes belong to the monolith.

**Deliverables:** per-request [profile registry](src/services/ai/document-profiles.js), [order profile](src/services/ai/placement-order-profile.js), [order validator](src/validators/placement-order-fields.js), API examples and regression tests. The mixed live benchmark in task 15 covers synthetic orders. The main application developer owns matching returned locations against database records.

**Done when:** both required document types work through the same API with separate profiles.

## Stage 6. Integration and Evaluation

### 13. Test the Essential Scenarios

- [x] Valid text-based PDF, scanned PDF, JPG, and PNG through the full pipeline for both profiles.
- [x] Missing, invalid and uncertain fields, and provider-reported unreadable images.
- [x] Unsupported declared types and detected document-type mismatches.
- [x] Invalid JSON/Base64, corrupt files, and exceeded limits.
- [x] Missing/incorrect service tokens and declared medical types rejected before processing.
- [x] Provider and Python errors, bounded retries, and cleanup after failure.
- [x] Concurrent requests without mixed results.

**Verification:** `npm run verify` passed: 104 Node.js regression/contract tests, 5 Python integration tests, 7 full HTTP pipeline tests, and 26 standalone Python tests. The full pipeline uses real Python and a local HTTP provider fixture. See [TESTING.md](TESTING.md) for the coverage matrix. Live recognition quality and the main application workflow are separate checks.

**Done when:** tests verify expected responses, rather than only whether the service starts.

### 14. Handoff to the Main Application Developer

- [x] Document the request/response contract and examples in [OCR_API_CONTRACT.md](OCR_API_CONTRACT.md) and [openapi.json](openapi.json).
- [x] Provide startup, configuration and Postman instructions in [README.md](README.md) and [PLACEMENT_ORDERS.md](PLACEMENT_ORDERS.md).
- [x] Document retry, original-file retention and manual-entry expectations in [RELIABILITY.md](RELIABILITY.md).

**Ownership:** The teammate integrating FastAPI and the user interface owns the end-to-end application checks: uploads from the monolith, form prefilling and correction, saving confirmed values, manual entry after OCR failure, matching rooms to database records, and keeping service credentials server-side. The OCR implementation checklist continues with task 15.

### 15. Measure Accuracy and Performance

- [x] Prepare **30 synthetic documents** (15 of each required type) with ground truth from the source values used to generate them.
- [x] Define comparison, normalization, and genuinely absent-field scoring rules in advance.
- [x] Run a repeatable script to compare extracted results against ground truth before human correction.
- [x] Calculate accuracy and report overall, per-type and per-field results.
- [x] Measure local processing from admission to the final result under a documented sequential workload.
- [x] Compare both runs against **90% accuracy** and **15 seconds per document**.
- [x] Document the baseline miss, residual errors, and limitations in [EVALUATION.md](EVALUATION.md).

**Result:** `gpt-5.4-mini` matched **118/120** slots and processed **30/30** documents within 15 seconds after tuning. These are local results on the synthetic tuning corpus; independent templates and deployed load remain unmeasured.

**Done when:** a test dataset and a reproducible report with actual results are available.

## Stage 7. Extensions and Handover

### 16. Add Optional Document Types If Time Allows

- [ ] Placement form: clarify the fields, such as full name, phone number, and permanent address.
- [ ] Address registration application: clarify the locality and address fields.
- [ ] Add a profile, validators, sample documents, and checks for each type.
- [ ] Verify with the monolith developer that these types are processed only when requested.

**Done when:** optional profiles work without breaking the required ones.

### 17. Prepare Documentation and the Demonstration

- [x] Document runtime versions, dependencies, configuration, and clean startup in [README.md](README.md); provide `.env.example` without credentials.
- [x] Document supported types, fields, limits, statuses, and errors in [OCR_API_CONTRACT.md](OCR_API_CONTRACT.md) and [openapi.json](openapi.json).
- [x] Document internal access and HTTPS deployment guidance in [DEMO.md](DEMO.md); the main application developer owns deployed configuration.
- [x] Provide synthetic demo files and a Postman collection generator for certificate, placement order, partial result, and rejected request scenarios.
- [x] Include the live accuracy/timing report, known limitations, and reproduction commands in [EVALUATION.md](EVALUATION.md).
- [x] Install dependencies in a clean checkout, start the service in mock mode, run `npm run verify`, and replay all six demo requests against it.
- [x] Prepare the title, summary, review points, and compare link for a PR to `dev` in [DEMO.md](DEMO.md).

**Handoff status:** the local release materials are ready. Commit and push them before opening the PR so the remote compare view includes the final demo and setup files.

**Done when:** another teammate can start, integrate, and demonstrate the service using only its documentation.

## Final Checklist for My Deliverable

- [x] Certificates and placement orders are processed from input to structured output.
- [x] Uncertain and missing fields are flagged for review.
- [x] Declared medical types are rejected before Python or GPT is called.
- [x] The microservice has no permanent storage of originals or direct PostgreSQL access.
- [x] Confirmation and administrative decisions remain in the main application.
- [x] Integration contract, tests, measurements, and startup instructions are ready for handoff. Integration into the monolith is owned by its developer.
