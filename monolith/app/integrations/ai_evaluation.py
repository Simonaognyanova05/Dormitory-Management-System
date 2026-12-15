from typing import Any

import httpx
from pydantic import BaseModel

from app.config import get_settings
from app.integrations.errors import error_from_response, transport_error

SERVICE = "ai_evaluation"

# The order the service defines them in, for display.
CRITERIA = ("clarity", "motivation", "necessity", "compliance", "completeness")
CONDITIONS = ("residence", "parent_property", "university")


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

    def evaluate_letter(self, pdf: bytes, filename: str = "letter.pdf") -> LetterEvaluation:
        try:
            response = self._http.post(
                "/evaluate", files={"file": (filename, pdf, "application/pdf")}
            )
        except httpx.HTTPError as exc:
            raise transport_error(SERVICE, exc) from exc

        if response.status_code != 200:
            raise error_from_response(SERVICE, response)

        return LetterEvaluation.model_validate(response.json())

    def close(self) -> None:
        self._http.close()


def get_ai_evaluation_client() -> AiEvaluationClient:
    s = get_settings()
    return AiEvaluationClient(s.ai_evaluation_url, s.ai_evaluation_token, s.ai_evaluation_timeout_seconds)
