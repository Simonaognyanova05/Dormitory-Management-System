import uuid
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.applications.models import (
    Application,
    ApplicationStatus,
    ApplicationStatusHistory,
)


def create_application(db: Session, student_id: uuid.UUID) -> Application:
    """Add a new draft. The caller commits."""
    application = Application(
        id=uuid.uuid4(),
        student_id=student_id,
        status=ApplicationStatus.DRAFT,
    )
    db.add(application)
    db.flush()  # hits the unique index now, and fills created_at/updated_at
    db.refresh(application)
    return application


def get_application(
    db: Session, application_id: uuid.UUID, for_update: bool = False
) -> Application | None:
    """Find an application. With for_update, lock its row until the transaction ends."""
    query = select(Application).where(Application.id == application_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalars(query).first()


def get_open_application(db: Session, student_id: uuid.UUID) -> Application | None:
    """The student's application that is not rejected, if there is one."""
    query = select(Application).where(
        Application.student_id == student_id,
        Application.status != ApplicationStatus.REJECTED,
    )
    return db.scalars(query).first()


def list_applications(
    db: Session,
    *,
    offset: int,
    limit: int,
    student_ids: list[uuid.UUID] | None = None,
    status: ApplicationStatus | None = None,
) -> tuple[list[Application], int]:
    """One page of applications, newest first, and the total count.

    student_ids=None means every student; an empty list means none.
    """
    query = select(Application)
    if student_ids is not None:
        query = query.where(Application.student_id.in_(student_ids))
    if status is not None:
        query = query.where(Application.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = query.order_by(Application.created_at.desc(), Application.id).offset(offset).limit(limit)
    return list(db.scalars(page)), total


def set_status(
    db: Session, application: Application, status: ApplicationStatus, **fields: object
) -> None:
    """Write the new status and any other changed columns. The caller commits."""
    application.status = status
    for name, value in fields.items():
        setattr(application, name, value)
    application.updated_at = datetime.now(UTC)


def touch(db: Session, application: Application) -> None:
    """Mark the application as changed (its data lives in the student profile)."""
    application.updated_at = datetime.now(UTC)


def add_history(
    db: Session,
    application_id: uuid.UUID,
    from_status: ApplicationStatus | None,
    to_status: ApplicationStatus,
    changed_by: uuid.UUID,
    reason: str | None,
) -> ApplicationStatusHistory:
    """Add a row to the status history. The caller commits."""
    row = ApplicationStatusHistory(
        id=uuid.uuid4(),
        application_id=application_id,
        from_status=from_status,
        to_status=to_status,
        changed_by=changed_by,
        reason=reason,
        changed_at=datetime.now(UTC),
    )
    db.add(row)
    return row


def list_history(db: Session, application_id: uuid.UUID) -> list[ApplicationStatusHistory]:
    """The status history of one application, oldest first."""
    query = (
        select(ApplicationStatusHistory)
        .where(ApplicationStatusHistory.application_id == application_id)
        .order_by(ApplicationStatusHistory.changed_at, ApplicationStatusHistory.id)
    )
    return list(db.scalars(query))


def count_by_status(
    db: Session, created_from: date | None = None, created_to: date | None = None
) -> dict[str, int]:
    """Applications per status, created within the given days (both inclusive)."""
    query = select(Application.status, func.count()).group_by(Application.status)
    if created_from is not None:
        query = query.where(func.date(Application.created_at) >= created_from)
    if created_to is not None:
        query = query.where(func.date(Application.created_at) <= created_to)
    return {status: count for status, count in db.execute(query)}
