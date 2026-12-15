"""
University Dormitory Motivational Letter Evaluation API

Receives a text-based PDF containing a Bulgarian motivational letter,
extracts its text, sends it to Jev (https://docs.typesafe.ai), and
returns an evaluation.

IMPORTANT:
- Eligibility is assessed only from claims in the letter. It is NOT proof
  of residence, property ownership, or university enrolment.
- Scanned/image-only PDFs are rejected with the code no_text.

Errors are returned as {"error": {"code", "message", "retryable"}}, like the
OCR service. Every call but /health needs the X-Service-Token header.
"""

import hashlib
import hmac
import os
from typing import Any

import fitz  # PyMuPDF
import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Header, Request, UploadFile
from fastapi.responses import JSONResponse

load_dotenv()

JEV_API_KEY = os.getenv("JEV_API_KEY")
JEV_API_URL = os.getenv(
    "JEV_API_URL",
    "https://api.typesafe.ai/v1/systemone",
)
JEV_MODEL = "jev-latest"
SERVICE_TOKEN = os.getenv("SERVICE_TOKEN", "").strip()

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_PAGES = 20

app = FastAPI(
    title="University Dormitory Evaluation Service",
    description="Evaluates Bulgarian student motivational letters.",
    version="1.0.0",
)


class ServiceFailure(Exception):
    def __init__(self, status_code: int, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable


@app.exception_handler(ServiceFailure)
async def service_failure_handler(request: Request, exc: ServiceFailure) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message, "retryable": exc.retryable}},
    )


def require_service_token(x_service_token: str | None = Header(default=None)) -> None:
    if not SERVICE_TOKEN:
        raise ServiceFailure(503, "service_not_configured", "SERVICE_TOKEN is not configured.")
    supplied = hashlib.sha256((x_service_token or "").encode()).digest()
    expected = hashlib.sha256(SERVICE_TOKEN.encode()).digest()
    if x_service_token is None or not hmac.compare_digest(supplied, expected):
        raise ServiceFailure(401, "unauthorized", "A valid service token is required.")

SCORE_LEVELS = [
    "1 - Много слабо: критерият практически не е покрит.",
    "2 - Слабо: критерият е покрит в ограничена степен.",
    "3 - Задоволително: критерият е покрит частично или достатъчно.",
    "4 - Добро: критерият е покрит убедително.",
    "5 - Отлично: критерият е покрит изчерпателно и убедително.",
]

EVALUATION_CRITERIA = {
    "clarity": "Яснота на изложението",
    "motivation": "Мотивация",
    "necessity": "Аргументация на необходимостта",
    "compliance": "Съответствие с условията",
    "completeness": "Пълнота",
}

ELIGIBILITY_RULES = {
    "residence": {
        "name": "Местоживеене",
        "instructions": (
            "Определи дали според мотивационното писмо студентът "
            "е жител на населено място извън София. Ако информацията "
            "липсва или е неясна, избери unknown."
        ),
    },
    "parent_property": {
        "name": "Собственост на родителите",
        "instructions": (
            "Определи дали според мотивационното писмо нито един от "
            "родителите на студента не притежава недвижим имот в град "
            "София. Ако информацията липсва или е неясна, избери unknown."
        ),
    },
    "university": {
        "name": "Университет",
        "instructions": (
            "Определи дали студентът е записан в момента във висше "
            "училище, намиращо се в град София. Приема се всеки "
            "университет в София, а не само университетът, който "
            "управлява общежитието. Ако информацията липсва или е "
            "неясна, избери unknown."
        ),
    },
}

ELIGIBILITY_OPTIONS = {
    "met": "Условието е изпълнено според информацията в писмото.",
    "not_met": "Условието не е изпълнено според информацията в писмото.",
    "unknown": "Недостатъчно информация за определяне.",
}


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract selectable text from a PDF held in memory."""
    try:
        with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.page_count > MAX_PAGES:
                raise ServiceFailure(
                    413, "too_many_pages", f"PDF exceeds the {MAX_PAGES}-page limit."
                )

            extracted_text = "\n".join(
                page.get_text("text") for page in document
            ).strip()

    except ServiceFailure:
        raise
    except Exception as exc:
        raise ServiceFailure(400, "invalid_pdf", "Invalid or unreadable PDF file.") from exc

    if not extracted_text:
        raise ServiceFailure(
            422,
            "no_text",
            "No selectable text was found: the PDF looks scanned. "
            "Upload a PDF saved from a text editor.",
        )

    return extracted_text


def build_jev_request(letter_text: str) -> dict[str, Any]:
    """Build the Jev request using the prototype question structure."""
    questions: dict[str, Any] = {}

    for key, criterion_name in EVALUATION_CRITERIA.items():
        questions[key] = {
            "type": "score",
            "instructions": (
                f"Оцени мотивационното писмо по критерий: "
                f"{criterion_name}. Оценявай само качеството и "
                "информацията в самото писмо. Не измисляй липсващи "
                "факти. Използвай скалата от 1 до 5."
            ),
            "criteria": SCORE_LEVELS,
        }

    for key, rule in ELIGIBILITY_RULES.items():
        questions[f"eligibility_{key}"] = {
            "type": "choice",
            "instructions": rule["instructions"],
            "criteria": ELIGIBILITY_OPTIONS,
        }

    return {
        "model": JEV_MODEL,
        "state": {
            "document_type": "Bulgarian student motivational letter",
            "document_text": letter_text,
            "evaluation_instructions": (
                "Документът е мотивационно писмо на български език "
                "за кандидатстване за студентско общежитие. Оценявай "
                "само наличните доказателства в текста. Не прави "
                "предположения за липсващи факти."
            ),
        },
        "questions": questions,
    }


async def evaluate_with_jev(letter_text: str) -> dict[str, Any]:
    if not JEV_API_KEY:
        raise ServiceFailure(503, "service_not_configured", "JEV_API_KEY is not configured.")

    payload = build_jev_request(letter_text)
    headers = {
        "Authorization": f"Bearer {JEV_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                JEV_API_URL,
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            return response.json()

    except httpx.TimeoutException as exc:
        raise ServiceFailure(504, "provider_timeout", "Jev API request timed out.", True) from exc
    except httpx.HTTPStatusError as exc:
        # Do not return the provider's full response body: it may contain
        # sensitive data from the submitted motivational letter.
        status = exc.response.status_code
        if status == 429 or status >= 500:
            raise ServiceFailure(
                502, "provider_unavailable", f"Jev API returned HTTP {status}.", True
            ) from exc
        # 401, 402, 403...: the key or the account; retrying will not help.
        raise ServiceFailure(
            502, "provider_rejected", f"Jev API rejected the request with HTTP {status}."
        ) from exc
    except httpx.RequestError as exc:
        raise ServiceFailure(502, "provider_unavailable", "Could not connect to Jev API.", True) from exc
    except ValueError as exc:
        raise ServiceFailure(502, "provider_bad_response", "Jev API did not return valid JSON.") from exc


def process_evaluation(jev_response: dict[str, Any]) -> dict[str, Any]:
    """Convert the Jev response, {model, answers, usage}, to the service response.

    A score answer is the expected level index, 0 to len(criteria) - 1 (0-4 here),
    so 1 is added to give 1-5.
    """
    answers = jev_response.get("answers")

    if not isinstance(answers, dict):
        raise ServiceFailure(502, "provider_bad_response", "Unexpected Jev response: missing 'answers' object.")

    scores: dict[str, Any] = {}

    for key, criterion_name in EVALUATION_CRITERIA.items():
        answer = answers.get(key)

        if not isinstance(answer, dict):
            raise ServiceFailure(502, "provider_bad_response", f"Missing or invalid Jev score for '{key}'.")

        try:
            raw_score = float(answer["score"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ServiceFailure(502, "provider_bad_response", f"Jev returned an invalid score for '{key}'.") from exc

        if not 0 <= raw_score <= len(SCORE_LEVELS) - 1:
            raise ServiceFailure(502, "provider_bad_response", f"Jev score for '{key}' was outside 0-{len(SCORE_LEVELS) - 1}.")

        scores[key] = {
            "criterion": criterion_name,
            "score": round(raw_score + 1, 2),
            "confidence": answer.get("confidence"),
            "probabilities": answer.get("probabilities"),
        }

    eligibility: dict[str, Any] = {}

    for key, rule in ELIGIBILITY_RULES.items():
        answer = answers.get(f"eligibility_{key}")

        if not isinstance(answer, dict):
            raise ServiceFailure(502, "provider_bad_response", f"Missing or invalid eligibility result: '{key}'.")

        selected = answer.get("choice")
        if selected not in ELIGIBILITY_OPTIONS:
            raise ServiceFailure(502, "provider_bad_response", f"Unexpected eligibility choice for '{key}'.")

        eligibility[key] = {
            "requirement": rule["name"],
            "status": selected,
            "description": ELIGIBILITY_OPTIONS[selected],
            "confidence": answer.get("confidence"),
        }

    statuses = [item["status"] for item in eligibility.values()]

    if "not_met" in statuses:
        eligibility_result = "not_eligible_according_to_letter"
    elif all(status == "met" for status in statuses):
        eligibility_result = "all_conditions_indicated_as_met"
    else:
        eligibility_result = "manual_review"

    overall_score = round(
        sum(item["score"] for item in scores.values()) / len(scores),
        2,
    )

    return {
        "evaluation": scores,
        "overall_score": overall_score,
        "eligibility": eligibility,
        "eligibility_result": eligibility_result,
        "jev_metadata": {
            "model": jev_response.get("model", JEV_MODEL),
            "usage": jev_response.get("usage"),
        },
        "notice": (
            "This is an AI-assisted assessment of the letter only. "
            "Verify eligibility against official documents."
        ),
    }


@app.post("/evaluate", dependencies=[Depends(require_service_token)])
async def evaluate_student_letter(file: UploadFile = File(...)):
    """Upload one PDF motivational letter and receive its evaluation."""
    filename = (file.filename or "").lower()

    if not filename.endswith(".pdf"):
        raise ServiceFailure(400, "not_pdf", "Only PDF files are accepted.")

    pdf_bytes = await file.read(MAX_FILE_SIZE + 1)
    await file.close()

    if len(pdf_bytes) > MAX_FILE_SIZE:
        raise ServiceFailure(413, "file_too_large", "Maximum PDF size is 10 MB.")

    if not pdf_bytes.startswith(b"%PDF-"):
        raise ServiceFailure(400, "not_pdf", "Uploaded file does not have a valid PDF signature.")

    letter_text = extract_pdf_text(pdf_bytes)
    jev_response = await evaluate_with_jev(letter_text)
    return process_evaluation(jev_response)


@app.get("/health")
async def health_check():
    return {
        "status": "running",
        "service": "Dormitory Evaluation API",
        "model": JEV_MODEL,
    }
