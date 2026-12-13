import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class ApplicationStatusChanged:
    """Published by ApplicationService.change_status; the notifications module listens (FR-11)."""

    application_id: uuid.UUID
    student_id: uuid.UUID
    from_status: str
    to_status: str
    actor_id: uuid.UUID
    reason: str | None
