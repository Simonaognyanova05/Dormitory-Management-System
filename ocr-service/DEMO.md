# OCR Demo and Handoff

## Start the service

Follow the [clean setup in README](README.md#run-locally). Set `SERVICE_TOKEN` to a nonempty value in `.env`, use the Python executable from your virtual environment, and run `npm start`. Leave `AI_PROVIDER=mock` for the offline rehearsal. For live OCR, set `AI_PROVIDER=openai`, `OPENAI_API_KEY` and a compatible `OPENAI_MODEL`, then restart the server.

## Generate and import the collection

With `ocr-service/` as your working directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe python/generate_benchmark_dataset.py
.\.venv\Scripts\python.exe python/generate_order_demo.py
node scripts/generate-postman-demo.js
```

If the generated sample folders already exist, reuse them and run only the Node command. On Linux/macOS, substitute `.venv/bin/python` above. Import `tmp/dormitory-ocr-demo.postman_collection.json` in Postman. The synthetic files are embedded in the requests, so Postman does not need access to the local source files after import. Generated artifacts are ignored by Git.

Set the collection's local `serviceToken` variable to the same value as `SERVICE_TOKEN` and keep `baseUrl` at `http://127.0.0.1:3000` unless you deliberately chose another port. Set `demoProvider` to match the server (`mock` or `openai`). The OpenAI key stays in the server configuration; Postman sends only the service token.

## Suggested walkthrough

| Request | Expected result |
| --- | --- |
| **01 Health** | `200`, `status: ok`. |
| **02 Student certificate** | Live: all four expected fields, including the leading-zero faculty number. Mock: fixed fields with `partial` and `mock_result`. |
| **03 Placement order** | Live: order number `РД-001`, order date `2026-11-03`, dormitory `01`, room `012А` (Cyrillic suffix). Mock: labeled fixed values. |
| **04 Certificate with missing specialty** | Live: `200 partial`, `specialty: null`, and a `missing` issue. Mock: always `partial` with `mock_result`; it does not detect the missing field. |
| **05 Invalid Base64** | `400 invalid_base64` before Python or OpenAI is called. |
| **06 Missing service token** | `401 unauthorized`. |

Show the response's `fields`, `fieldIssues` and `warnings`, then open [EVALUATION.md](EVALUATION.md): the tuned run matched 118/120 fields on 30 synthetic documents, all within 15 seconds in the local sequential run. Live tests on these sample requests can incur API charges, and individual recognition results may vary.

## Integration boundary

Use the [API contract](OCR_API_CONTRACT.md) and [OpenAPI spec](openapi.json) for the backend-to-backend call. Bind to loopback when both services run on the same host; for separate containers, bind to `0.0.0.0` only within the internal network and route to the OCR service by its internal address. Use HTTPS through a trusted proxy when the request crosses a host/network boundary. Confirm the deployment address and TLS termination with the integration owner. Keep both secrets server-side. The monolith developer owns uploads, document retention, retries, form review and saving confirmed data.

## Pull Request draft

- **Base:** `dev`
- **Head:** `ocr-microservice`
- **Title:** `Add dormitory OCR microservice for certificates and placement orders`
- **Summary:** Express API with authenticated document intake, Python preprocessing, GPT Vision extraction, profile validation and local mock/demo mode.
- **Verification:** `npm run verify` from a clean checkout, six collection requests replayed against the local mock service, and the synthetic live benchmark in [EVALUATION.md](EVALUATION.md).
- **Review point:** confirm the internal endpoint and deployment configuration with the integration owner. The [compare view](https://github.com/Simonaognyanova05/Dormitory-Management-System/compare/dev...ocr-microservice?expand=1) reflects the pushed branch.
