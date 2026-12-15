import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from app.modules.applications.models import ApplicationStatus


class ApplicationUpdate(BaseModel):
    """What a student may change while the application is a draft or needs correction.

    The data is stored in the student's profile (FR-06), so it is shared by
    every application of the student. Only the fields sent are changed.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=32)
    faculty_number: str | None = Field(default=None, max_length=12)
    specialty: str | None = Field(default=None, max_length=200)
    course: int | None = Field(default=None, ge=1, le=6)
    permanent_address: str | None = Field(default=None, max_length=300)

    @field_validator("full_name")
    @classmethod
    def full_name_not_empty(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise PydanticCustomError("required", "Full name cannot be empty.")
        return value.strip()

    @field_validator("phone", "faculty_number", "specialty", "permanent_address")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class StatusChangeRequest(BaseModel):
    target_status: ApplicationStatus
    reason: str | None = Field(default=None, max_length=2000)


class StudentOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str


class ApplicantData(BaseModel):
    """The data the student filled in."""

    full_name: str
    email: str
    phone: str | None
    faculty_number: str | None
    specialty: str | None
    course: int | None
    permanent_address: str | None


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: ApplicationStatus | None
    to_status: ApplicationStatus
    changed_by: uuid.UUID
    reason: str | None
    changed_at: datetime


class ApplicationSummary(BaseModel):
    """One row of the application list."""

    id: uuid.UUID
    status: ApplicationStatus
    student: StudentOut
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(BaseModel):
    """One application with the student's data and the status history."""

    id: uuid.UUID
    student_id: uuid.UUID
    status: ApplicationStatus
    submitted_at: datetime | None
    admin_note: str | None
    decision_reason: str | None
    created_at: datetime
    updated_at: datetime
    editable: bool
    applicant: ApplicantData
    history: list[StatusHistoryOut]


class MissingItem(BaseModel):
    """One thing that must be filled in or uploaded before submitting."""

    kind: str  # "field" or "document"
    name: str
    message: str
