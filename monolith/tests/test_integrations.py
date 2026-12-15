import base64
import json

import httpx
import pytest

from app.integrations.ai_evaluation import AiEvaluationClient
from app.integrations.errors import ServiceError
from app.integrations.ocr import OcrClient


def ocr_client(handler) -> OcrClient:
    return OcrClient("http://ocr", "secret", 5, transport=httpx.MockTransport(handler))


def ai_client(handler) -> AiEvaluationClient:
    return AiEvaluationClient("http://ai", "secret", 5, transport=httpx.MockTransport(handler))


def test_ocr_sends_contract_request_and_maps_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["token"] = request.headers["X-Service-Token"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "documentId": "doc-1",
                "documentType": "student_certificate",
                "detectedDocumentType": "student_certificate",
                "status": "partial",
                "fields": {
                    "fullName": "Иван Иванов",
                    "facultyNumber": "001234567",
                    "specialty": None,
                    "yearOfStudy": 2,
                },
                "fieldIssues": [{"field": "specialty", "code": "missing", "message": "-"}],
                "warnings": [],
                "requiresManualReview": True,
            },
        )

    result = ocr_client(handler).process(
        "doc-1", "student_status_certificate", "application/pdf", b"%PDF-1.4"
    )

    assert seen["path"] == "/api/v1/ocr/process"
    assert seen["token"] == "secret"
    assert seen["body"]["documentType"] == "student_certificate"
    assert base64.b64decode(seen["body"]["file"]["contentBase64"]) == b"%PDF-1.4"
    assert result.detected_type == "student_status_certificate"
    assert result.fields == {
        "full_name": "Иван Иванов",
        "faculty_number": "001234567",
        "specialty": None,
        "course": 2,
    }
    assert result.field_issues[0].field == "specialty"


def test_ocr_rejects_medical_documents_without_calling_service():
    def handler(request):
        raise AssertionError("must not be called")

    with pytest.raises(ValueError):
        ocr_client(handler).process("doc-1", "medical", "application/pdf", b"x")


def test_ocr_error_envelope_becomes_service_error():
    def handler(request):
        return httpx.Response(
            503,
            json={
                "error": {
                    "code": "provider_unavailable",
                    "message": "down",
                    "retryable": True,
                    "details": {"retryAfterSeconds": 7},
                }
            },
        )

    with pytest.raises(ServiceError) as info:
        ocr_client(handler).process("d", "placement_order", "image/png", b"x")

    assert info.value.code == "provider_unavailable"
    assert info.value.retryable is True
    assert info.value.retry_after_seconds == 7


def test_ocr_connection_failure_is_retryable():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ServiceError) as info:
        ocr_client(handler).process("d", "placement_order", "image/png", b"x")

    assert info.value.code == "unreachable"
    assert info.value.retryable is True


def test_ai_evaluation_parses_result():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/evaluate"
        assert request.headers["X-Service-Token"] == "secret"
        assert b"application/pdf" in request.content
        return httpx.Response(
            200,
            json={
                "evaluation": {
                    "clarity": {"criterion": "Яснота", "score": 4.0, "confidence": 0.8}
                },
                "overall_score": 4.0,
                "eligibility": {
                    "residence": {
                        "requirement": "Местоживеене",
                        "status": "met",
                        "description": "-",
                    }
                },
                "eligibility_result": "manual_review",
                "notice": "ignored",
            },
        )

    result = ai_client(handler).evaluate_letter(b"%PDF-1.4")

    assert result.overall_score == 4.0
    assert result.evaluation["clarity"].score == 4.0
    assert result.eligibility["residence"].status == "met"
    assert result.eligibility_result == "manual_review"


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [(422, "no_text", False), (502, "provider_rejected", False), (502, "provider_unavailable", True)],
)
def test_ai_evaluation_errors(status, code, retryable):
    def handler(request):
        return httpx.Response(status, json={"error": {"code": code, "message": "problem", "retryable": retryable}})

    with pytest.raises(ServiceError) as info:
        ai_client(handler).evaluate_letter(b"%PDF-1.4")

    assert (info.value.status_code, info.value.code) == (status, code)
    assert info.value.retryable is retryable
    assert info.value.message == "problem"


def test_ai_evaluation_error_without_a_body_is_retried_only_when_the_gateway_failed():
    with pytest.raises(ServiceError) as info:
        ai_client(lambda request: httpx.Response(504)).evaluate_letter(b"%PDF-1.4")

    assert (info.value.code, info.value.retryable) == ("http_error", True)
