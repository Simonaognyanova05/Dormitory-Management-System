# OCR Regression and Integration Tests

Run all checks from the repository root:

```powershell
npm ci
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r python/requirements.txt
npm run verify
```

The runner uses `PYTHON_COMMAND` from the environment or `.env`, then the local `.venv` if available, then `python`. On Linux/macOS, use `python3 -m venv .venv` and `.venv/bin/python -m pip install -r python/requirements.txt`. Tests use generated documents and local fixtures; no GPT key or separately running server is required.

| Command | Scope |
| --- | --- |
| `npm test` | Node.js regressions and OpenAPI example validation, without Python |
| `npm run test:python` | Python integration and full HTTP pipeline |
| `npm run test:e2e` | Full HTTP pipeline only |
| `npm run verify` | JavaScript syntax, all Node.js suites above, and standalone Python tests |

## Task 13 Coverage

| Scenario | Checks and expected behavior |
| --- | --- |
| Text PDF, image-only PDF, JPG and PNG | [E2E](tests/e2e.test.js) covers all four formats for both profiles. The local provider verifies prepared RGB PNGs and page order. |
| Missing, invalid, uncertain and unreadable values | [E2E](tests/e2e.test.js) checks `200 partial` with field issues and `422 unreadable_document`. The profile suites check normalization and calendar rules. |
| Unsupported or mismatched type | [Admission](tests/request-handling.test.js) rejects unsupported types before processing. [E2E](tests/e2e.test.js) verifies the requested field set is retained with `document_type_mismatch`, and a provider-reported medical detection yields `422`. |
| Bad JSON/Base64, corrupt input and exceeded limits | [Admission](tests/request-handling.test.js) and [E2E](tests/e2e.test.js) check error codes and confirm rejected input does not start processing. [Contract tests](tests/api-contract.test.js) check maximum-length Base64 without a schema-validator stack overflow. |
| Missing or incorrect service token and declared medical input | [Admission](tests/request-handling.test.js) verifies rejection before the processor; [E2E](tests/e2e.test.js) also checks that wrong-token and declared medical requests do not start Python or call the provider. |
| Provider/Python errors, retry and cleanup | [E2E](tests/e2e.test.js) checks a malformed provider response followed by one retry without rerunning Python, missing configuration, unavailable Python and timeout. [Reliability](tests/reliability.test.js) and [subprocess tests](tests/python-preprocessor.test.js) cover exhausted retries, cancellation and process cleanup. |
| Concurrent profiles | [E2E](tests/e2e.test.js) checks that simultaneous requests keep independent IDs and field sets. [Python integration](tests/python-integration.test.js) also verifies that distinct image contents do not mix. |

The E2E suite runs Express, file inspection, the Python worker, the HTTP vision adapter and field validation. The external provider is a local HTTP fixture with controlled responses. API replies are checked against the OpenAPI schemas as well as scenario-specific assertions. Live recognition quality is measured separately using [EVALUATION.md](EVALUATION.md). The teammate integrating the monolith and UI owns verification of the full application workflow; the OCR handoff is documented in [task 14](OCR_TASKS.md#14-handoff-to-the-main-application-developer).
