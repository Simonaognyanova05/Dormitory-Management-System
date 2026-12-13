import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import now_column, fk, one_of, uuid_pk
from app.db import Base


class DocumentType(StrEnum):
    STUDENT_STATUS_CERTIFICATE = "student_status_certificate"
    PLACEMENT_ORDER = "placement_order"
    PLACEMENT_FORM = "placement_form"
    ADDRESS_REGISTRATION = "address_registration"
    MEDICAL = "medical"
    MOTIVATIONAL_LETTER = "motivational_letter"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    NEEDS_REPLACEMENT = "needs_replacement"


class ProcessingStatus(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    NOT_STARTED = "not_started"
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id", index=True)
    doc_type: Mapped[str] = mapped_column(String(40))
    original_filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(64), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = now_column()
    review_status: Mapped[str] = mapped_column(String(20), default=ReviewStatus.PENDING)
    processing_status: Mapped[str] = mapped_column(String(20))

    __table_args__ = (
        one_of("doc_type", DocumentType),
        one_of("review_status", ReviewStatus),
        one_of("processing_status", ProcessingStatus),
    )
