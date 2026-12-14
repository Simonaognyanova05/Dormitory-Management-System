import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.documents.models import DocumentType, ProcessingStatus, ReviewStatus


class DocumentOut(BaseModel):
    id: uuid.UUID
    application_id: uuid.UUID
    doc_type: DocumentType
    original_filename: str
    mime_type: str
    size_bytes: int
    uploaded_at: datetime
    review_status: ReviewStatus
    processing_status: ProcessingStatus
    extraction_error: str | None = None  # code of the last failed attempt
    extraction_warning: str | None = None  # e.g. document_type_mismatch
    fields_confirmed: bool


class FieldOut(BaseModel):
    name: str
    extracted_value: str | None
    confirmed_value: str | None
    state: str | None  # None: not extracted and not entered yet
    issues: list[str]  # missing, invalid_format, uncertain


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    overall_score: float
    eligibility_result: str
    scores: dict[str, dict]  # per criterion: criterion, score (1-5), confidence
    eligibility: dict[str, dict]  # per condition: requirement, status, description, confidence
    created_at: datetime


class FieldValue(BaseModel):
    name: str
    value: str = Field(max_length=300)


class ConfirmFields(BaseModel):
    """The values the student checked or typed. Only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid")

    fields: list[FieldValue] = Field(min_length=1)
