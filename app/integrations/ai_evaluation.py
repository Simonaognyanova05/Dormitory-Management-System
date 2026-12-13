from typing import Any

import httpx
from pydantic import BaseModel

from app.config import get_settings
from app.integrations.errors import ServiceError, transport_error

SERVICE = "ai_evaluation"


class CriterionScore(BaseModel):
    criterion: str
    score: float
    confidence: Any = None


class EligibilityCheck(BaseModel):
    requirement: str
    status: str
    description: str
    confidence: Any = None


class LetterEvaluation(BaseModel):
    evaluation: dict[str, CriterionScore]
    overall_score: float
    eligibility: dict[str, EligibilityCheck]
    eligibility_result: str


class AiEvaluationClient:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout_seconds, transport=transport)

    def evaluate_letter(self, pdf: bytes, filename: str = "letter.pdf") -> LetterEvaluation:
        try:
            response = self._http.post(
                "/evaluate", files={"file": (filename, pdf, "application/pdf")}
            )
        except httpx.HTTPError as exc:
            raise transport_error(SERVICE, exc) from exc

        if response.status_code != 200:
            try:
                message = str(response.json()["detail"])
            except (ValueError, KeyError, TypeError):
                message = response.reason_phrase
            raise ServiceError(
                SERVICE,
                response.status_code,
                f"http_{response.status_code}",
                message,
                retryable=response.status_code in (502, 503, 504),
            )

        return LetterEvaluation.model_validate(response.json())

    def close(self) -> None:
        self._http.close()


def get_ai_evaluation_client() -> AiEvaluationClient:
    s = get_settings()
    return AiEvaluationClient(s.ai_evaluation_url, s.ai_evaluation_timeout_seconds)
