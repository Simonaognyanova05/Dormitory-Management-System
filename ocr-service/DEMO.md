# OCR Demo and Handoff

## Start the service

Follow the [clean setup in README](README.md#run-locally). Set `SERVICE_TOKEN` to a nonempty value in `.env`, use the Python executable from your virtual environment, and run `npm start`. Leave `AI_PROVIDER=mock` for the offline rehearsal. For live OCR, set `AI_PROVIDER=openai`, `OPENAI_API_KEY` and a compatible `OPENAI_MODEL`, then restart the server.

## Prepare requests in Postman

With `ocr-service/` as your working directory in PowerShell:

```powershell
.\.venv\Scripts\python.exe python/generate_benchmark_dataset.py
.\.venv\Scripts\python.exe python/generate_order_demo.py
```

If the sample folders already exist, reuse them. On Linux/macOS, substitute `.venv/bin/python` above. Use `tmp/benchmark-certificates/cert-001.png`, `tmp/order-demo/placement-order.pdf`, and the certificate with `quality: "missing_specialty"` in `tmp/benchmark-certificates/dataset.json`.

Import [openapi.json](openapi.json) or create a request manually using the [API contract](OCR_API_CONTRACT.md#6-testing-with-postman). Set `X-Service-Token` to the server's `SERVICE_TOKEN` and use `http://127.0.0.1:3000` unless you configured a different port. Replace the sample Base64 with the contents of the chosen demo file as shown in the contract.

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
- **Verification:** [automated tests](TESTING.md), the local HTTP walkthrough above, and the synthetic live benchmark in [EVALUATION.md](EVALUATION.md).
- **Review point:** confirm the internal endpoint and deployment configuration with the integration owner. The [compare view](https://github.com/Simonaognyanova05/Dormitory-Management-System/compare/dev...ocr-microservice?expand=1) reflects the pushed branch.
