import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import DateTime, Index, Numeric, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import now_column, fk, one_of, uuid_pk
from app.db import Base


class JobKind(StrEnum):
    OCR = "ocr"
    LETTER_EVALUATION = "letter_evaluation"


class JobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"


class FieldState(StrEnum):
    EXTRACTED = "extracted"
    CORRECTED = "corrected"
    CONFIRMED = "confirmed"


class EligibilityResult(StrEnum):
    NOT_ELIGIBLE = "not_eligible_according_to_letter"
    ALL_MET = "all_conditions_indicated_as_met"
    MANUAL_REVIEW = "manual_review"


class DocumentJob(Base):
    __tablename__ = "document_jobs"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = fk("documents.id", index=True)
    kind: Mapped[str] = mapped_column(String(20))
    attempt_no: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.PENDING)
    error_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = now_column()
    run_after: Mapped[datetime] = now_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        one_of("kind", JobKind),
        one_of("status", JobStatus),
        UniqueConstraint("document_id", "kind", "attempt_no"),
        Index("ix_document_jobs_status_run_after", "status", "run_after"),
    )


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = fk("documents.id")
    field_name: Mapped[str] = mapped_column(String(50))
    extracted_value: Mapped[str | None] = mapped_column(Text)
    # OCR field issue codes: missing, invalid_format, uncertain.
    issue_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)), default=list, server_default="{}"
    )
    confirmed_value: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(20), default=FieldState.EXTRACTED)
    confirmed_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        one_of("state", FieldState),
        UniqueConstraint("document_id", "field_name"),
    )


class LetterEvaluation(Base):
    __tablename__ = "letter_evaluations"

    id: Mapped[uuid.UUID] = uuid_pk()
    document_id: Mapped[uuid.UUID] = fk("documents.id", unique=True)
    overall_score: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    eligibility_result: Mapped[str] = mapped_column(String(40))
    scores: Mapped[dict] = mapped_column(JSONB)
    eligibility: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = now_column()

    __table_args__ = (one_of("eligibility_result", EligibilityResult),)
