"""Applications: creating, editing, submitting and reviewing (FR-06 to FR-11, FR-24, FR-26, FR-27).

Every status change goes through ApplicationService.change_status, which uses
the TRANSITIONS table below (architecture document, section 4.1.1).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common import events
from app.common.errors import ApiError, Conflict, NotFound
from app.common.pagination import PageParams
from app.modules.applications import repository
from app.modules.applications.events import ApplicationStatusChanged
from app.modules.applications.models import Application, ApplicationStatus
from app.modules.applications.schemas import (
    ApplicantData,
    ApplicationDetail,
    ApplicationSummary,
    ApplicationUpdate,
    MissingItem,
    StatusHistoryOut,
    StudentOut,
)
from app.modules.documents import service as documents_service
from app.modules.documents.models import DocumentType
from app.modules.identity import service as identity_service
from app.modules.identity.models import Role, User

S = ApplicationStatus


@dataclass(frozen=True)
class Transition:
    role: Role  # who may make this change
    reason_required: bool = False


# `approved` and `rejected` are final.
TRANSITIONS: dict[tuple[ApplicationStatus, ApplicationStatus], Transition] = {
    (S.DRAFT, S.SUBMITTED): Transition(Role.STUDENT),
    (S.SUBMITTED, S.UNDER_REVIEW): Transition(Role.ADMIN),
    (S.UNDER_REVIEW, S.NEEDS_CORRECTION): Transition(Role.ADMIN, reason_required=True),
    (S.UNDER_REVIEW, S.APPROVED): Transition(Role.ADMIN),
    (S.UNDER_REVIEW, S.REJECTED): Transition(Role.ADMIN, reason_required=True),
    (S.NEEDS_CORRECTION, S.SUBMITTED): Transition(Role.STUDENT),
}

EDITABLE_STATUSES = frozenset({S.DRAFT, S.NEEDS_CORRECTION})

# Filled in before submission (FR-07), with the message shown to the student.
REQUIRED_FIELDS = {
    "faculty_number": "Enter your faculty number.",
    "specialty": "Enter your specialty.",
    "course": "Enter your course.",
    "permanent_address": "Enter your permanent address.",
}

# Uploaded, with extracted values confirmed, before submission (FR-07, FR-21).
REQUIRED_DOCUMENTS = {
    DocumentType.STUDENT_STATUS_CERTIFICATE: (
        "Upload your student status certificate and confirm its extracted values."
    ),
}


class StudentsOnly(ApiError):
    def __init__(self) -> None:
        super().__init__(403, "forbidden", "Only students can do this.")


class InvalidTransition(Conflict):
    def __init__(self, current: ApplicationStatus, target: ApplicationStatus, allowed: list[str]):
        super().__init__(
            "invalid_transition",
            f"An application cannot go from '{current}' to '{target}'.",
            {"from": current, "to": target, "allowed": allowed},
        )


class ReasonRequired(ApiError):
    def __init__(self, target: ApplicationStatus) -> None:
        super().__init__(
            422, "reason_required", f"A reason is required to set the status '{target}'.",
            {"to": target},
        )


class IncompleteApplication(ApiError):
    def __init__(self, missing: list[MissingItem]) -> None:
        super().__init__(
            422,
            "incomplete_application",
            "Fill in the missing data before submitting.",
            {"missing": [item.model_dump() for item in missing]},
        )


def allowed_targets(current: ApplicationStatus, role: str) -> list[str]:
    """Statuses this role may move an application to from `current`."""
    return [to for (frm, to), rule in TRANSITIONS.items() if frm == current and rule.role == role]


class ApplicationService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def change_status(
        self,
        application: Application,
        target: ApplicationStatus,
        actor: User,
        reason: str | None = None,
    ) -> Application:
        """The single entry point for changing an application's status.

        In one transaction: checks the transition and the actor's role, checks
        the required data before submission, writes the status and a history
        row, and publishes ApplicationStatusChanged.
        """
        current = ApplicationStatus(application.status)
        target = ApplicationStatus(target)
        reason = (reason or "").strip() or None

        rule = TRANSITIONS.get((current, target))
        if rule is None or rule.role != actor.role:
            raise InvalidTransition(current, target, allowed_targets(current, actor.role))
        if rule.role == Role.STUDENT and application.student_id != actor.id:
            raise NotFound("Application not found.")
        if rule.reason_required and reason is None:
            raise ReasonRequired(target)
        if target == S.SUBMITTED:
            missing = self.validate_for_submission(application)
            if missing:
                raise IncompleteApplication(missing)

        changes: dict[str, object] = {}
        if target == S.SUBMITTED:
            changes["submitted_at"] = datetime.now(UTC)
            changes["applicant_snapshot"] = self._current_applicant(application).model_dump()
        elif target == S.NEEDS_CORRECTION:
            changes["admin_note"] = reason
        elif target in (S.APPROVED, S.REJECTED):
            changes["decision_reason"] = reason

        try:
            repository.set_status(self.db, application, target, **changes)
            repository.add_history(self.db, application.id, current, target, actor.id, reason)
            events.publish(
                self.db,
                ApplicationStatusChanged(
                    application_id=application.id,
                    student_id=application.student_id,
                    from_status=current,
                    to_status=target,
                    actor_id=actor.id,
                    reason=reason,
                ),
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return application

    def validate_for_submission(self, application: Application) -> list[MissingItem]:
        """What is still missing before the application can be submitted (empty if nothing)."""
        _, profile = identity_service.get_student_details(self.db, application.student_id)
        missing = [
            MissingItem(kind="field", name=name, message=message)
            for name, message in REQUIRED_FIELDS.items()
            if getattr(profile, name) in (None, "")
        ]
        confirmed = documents_service.confirmed_document_types(self.db, application.id)
        missing += [
            MissingItem(kind="document", name=doc_type, message=message)
            for doc_type, message in REQUIRED_DOCUMENTS.items()
            if doc_type not in confirmed
        ]
        return missing

    def create(self, actor: User) -> Application:
        """Start a new draft. 409 application_exists if the student has one that is not rejected."""
        if actor.role != Role.STUDENT:
            raise StudentsOnly()
        if repository.get_open_application(self.db, actor.id) is not None:
            raise _application_exists()
        try:
            application = repository.create_application(self.db, actor.id)
            repository.add_history(self.db, application.id, None, S.DRAFT, actor.id, None)
            self.db.commit()
        except IntegrityError:
            # Two drafts created at the same moment: the unique index stops the second.
            self.db.rollback()
            raise _application_exists() from None
        return application

    def get_for(self, actor: User, application_id: uuid.UUID, for_update: bool = False) -> Application:
        """The application if the actor may see it. Another student's application is a 404."""
        application = repository.get_application(self.db, application_id, for_update=for_update)
        if application is None:
            raise NotFound("Application not found.")
        if actor.role != Role.ADMIN and application.student_id != actor.id:
            raise NotFound("Application not found.")
        return application

    def list_for(
        self,
        actor: User,
        page: PageParams,
        status: ApplicationStatus | None = None,
        q: str | None = None,
    ) -> tuple[list[ApplicationSummary], int]:
        """Students see their own applications; admins see all and may search by student."""
        if actor.role == Role.ADMIN:
            student_ids = identity_service.find_student_ids(self.db, q) if q and q.strip() else None
        else:
            student_ids = [actor.id]
        items, total = repository.list_applications(
            self.db,
            offset=page.offset,
            limit=page.page_size,
            student_ids=student_ids,
            status=status,
        )
        users = identity_service.get_users(self.db, [a.student_id for a in items])
        summaries = [
            ApplicationSummary(
                id=a.id,
                status=a.status,
                student=StudentOut(
                    id=a.student_id,
                    full_name=(_submitted(a) or {}).get("full_name", users[a.student_id].full_name),
                    email=users[a.student_id].email,
                ),
                submitted_at=a.submitted_at,
                created_at=a.created_at,
                updated_at=a.updated_at,
            )
            for a in items
        ]
        return summaries, total

    def update(self, actor: User, application_id: uuid.UUID, data: ApplicationUpdate) -> Application:
        """Change the student's data. Only in draft or needs_correction (409 not_editable)."""
        if actor.role != Role.STUDENT:
            raise StudentsOnly()
        application = self.get_for(actor, application_id, for_update=True)
        if application.status not in EDITABLE_STATUSES:
            raise Conflict(
                "not_editable",
                f"An application in status '{application.status}' cannot be changed.",
                {"status": application.status},
            )
        try:
            identity_service.update_student_details(
                self.db, actor.id, data.model_dump(exclude_unset=True)
            )
            repository.touch(self.db, application)
            self.db.commit()
        except IntegrityError:
            # faculty_number is unique across students.
            self.db.rollback()
            raise Conflict(
                "faculty_number_taken", "This faculty number belongs to another student."
            ) from None
        return application

    def submit(self, actor: User, application_id: uuid.UUID) -> Application:
        """Submit a draft, or resubmit after correction. 422 with the list of what is missing."""
        if actor.role != Role.STUDENT:
            raise StudentsOnly()
        application = self.get_for(actor, application_id, for_update=True)
        return self.change_status(application, S.SUBMITTED, actor)

    def review(
        self,
        actor: User,
        application_id: uuid.UUID,
        target: ApplicationStatus,
        reason: str | None,
    ) -> Application:
        """An admin changes the status (take for review, approve, reject, return for correction)."""
        application = self.get_for(actor, application_id, for_update=True)
        return self.change_status(application, target, actor, reason)

    def detail(self, application: Application) -> ApplicationDetail:
        """The full view of one application: student data and status history.

        Once submitted, the data is shown as it was submitted; while the student
        may edit it, the current profile is shown.
        """
        snapshot = _submitted(application)
        applicant = ApplicantData(**snapshot) if snapshot else self._current_applicant(application)
        history = repository.list_history(self.db, application.id)
        return ApplicationDetail(
            id=application.id,
            student_id=application.student_id,
            status=application.status,
            submitted_at=application.submitted_at,
            admin_note=application.admin_note,
            decision_reason=application.decision_reason,
            created_at=application.created_at,
            updated_at=application.updated_at,
            editable=application.status in EDITABLE_STATUSES,
            applicant=applicant,
            history=[StatusHistoryOut.model_validate(row) for row in history],
        )

    def _current_applicant(self, application: Application) -> ApplicantData:
        user, profile = identity_service.get_student_details(self.db, application.student_id)
        return ApplicantData(
            full_name=user.full_name,
            email=user.email,
            phone=user.phone,
            faculty_number=profile.faculty_number,
            specialty=profile.specialty,
            course=profile.course,
            permanent_address=profile.permanent_address,
        )


def _submitted(application: Application) -> dict | None:
    """The data saved at submission, if the student can no longer change it."""
    if application.status in EDITABLE_STATUSES:
        return None
    return application.applicant_snapshot


def _application_exists() -> Conflict:
    return Conflict(
        "application_exists",
        "You already have an application that is not rejected.",
    )


def count_by_status(
    db: Session, created_from: date | None = None, created_to: date | None = None
) -> dict[ApplicationStatus, int]:
    """Applications per status, every status included (FR-31)."""
    found = repository.count_by_status(db, created_from, created_to)
    return {status: found.get(status, 0) for status in ApplicationStatus}
