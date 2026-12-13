import base64

import httpx
from pydantic import BaseModel

from app.config import get_settings
from app.integrations.errors import ServiceError, transport_error

SERVICE = "ocr"

# Monolith document type -> OCR service document type.
DOCUMENT_TYPES = {
    "student_status_certificate": "student_certificate",
    "placement_order": "placement_order",
    "placement_form": "placement_form",
    "address_registration": "address_registration",
}
_OCR_TO_DOCUMENT_TYPE = {v: k for k, v in DOCUMENT_TYPES.items()}

FIELD_NAMES = {
    "fullName": "full_name",
    "facultyNumber": "faculty_number",
    "specialty": "specialty",
    "yearOfStudy": "course",
    "orderNumber": "order_number",
    "orderDate": "order_date",
    "dormitory": "dormitory",
    "room": "room",
    "phone": "phone",
    "permanentAddress": "permanent_address",
    "city": "city",
    "addressLine": "address_line",
}


class FieldIssue(BaseModel):
    field: str
    code: str
    message: str


class OcrResult(BaseModel):
    document_id: str
    document_type: str
    detected_type: str
    status: str
    fields: dict[str, str | int | None]
    field_issues: list[FieldIssue]
    warnings: list[str]
    requires_manual_review: bool


class OcrClient:
    def __init__(
        self,
        base_url: str,
        service_token: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            timeout=timeout_seconds,
            headers={"X-Service-Token": service_token},
            transport=transport,
        )

    def process(
        self, document_id: str, document_type: str, mime_type: str, content: bytes
    ) -> OcrResult:
        ocr_type = DOCUMENT_TYPES.get(document_type)
        if ocr_type is None:
            raise ValueError(f"Document type {document_type!r} is not sent to OCR.")

        body = {
            "documentId": document_id,
            "documentType": ocr_type,
            "file": {
                "mimeType": mime_type,
                "contentBase64": base64.b64encode(content).decode("ascii"),
            },
        }
        try:
            response = self._http.post("/api/v1/ocr/process", json=body)
        except httpx.HTTPError as exc:
            raise transport_error(SERVICE, exc) from exc

        if response.status_code != 200:
            raise _to_service_error(response)

        data = response.json()
        return OcrResult(
            document_id=data["documentId"],
            document_type=document_type,
            detected_type=_OCR_TO_DOCUMENT_TYPE.get(
                data["detectedDocumentType"], data["detectedDocumentType"]
            ),
            status=data["status"],
            fields={FIELD_NAMES.get(k, k): v for k, v in data["fields"].items()},
            field_issues=[
                FieldIssue(
                    field=FIELD_NAMES.get(i["field"], i["field"]),
                    code=i["code"],
                    message=i["message"],
                )
                for i in data["fieldIssues"]
            ],
            warnings=data["warnings"],
            requires_manual_review=data["requiresManualReview"],
        )

    def close(self) -> None:
        self._http.close()


def _to_service_error(response: httpx.Response) -> ServiceError:
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        error = {}

    retry_after = error.get("details", {}).get("retryAfterSeconds")
    if retry_after is None and response.headers.get("Retry-After", "").isdigit():
        retry_after = float(response.headers["Retry-After"])

    return ServiceError(
        SERVICE,
        response.status_code,
        error.get("code", "http_error"),
        error.get("message", response.reason_phrase),
        error.get("retryable", response.status_code in (502, 503, 504)),
        retry_after,
    )


def get_ocr_client() -> OcrClient:
    s = get_settings()
    return OcrClient(s.ocr_service_url, s.ocr_service_token, s.ocr_timeout_seconds)
