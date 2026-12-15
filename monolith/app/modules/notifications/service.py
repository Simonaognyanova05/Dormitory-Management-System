import uuid

from sqlalchemy.orm import Session

from app.common import events
from app.common.pagination import PageParams
from app.modules.applications.events import ApplicationStatusChanged
from app.modules.notifications import repository
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationOut, NotificationPage

MESSAGES = {
    "under_review": "Your application is under review.",
    "needs_correction": "Your application was returned for correction.",
    "approved": "Your application was approved.",
    "rejected": "Your application was rejected.",
}


def on_status_changed(db: Session, event: ApplicationStatusChanged) -> None:
    """Tell the student when someone else changes their application's status (FR-11)."""
    if event.actor_id == event.student_id:
        return
    message = MESSAGES.get(event.to_status, f"Your application's status is now {event.to_status}.")
    if event.reason:
        message += f" Reason: {event.reason}"
    repository.add(
        db,
        Notification(
            recipient_id=event.student_id,
            application_id=event.application_id,
            message=message,
            status=event.to_status,
            reason=event.reason,
        ),
    )


events.subscribe(ApplicationStatusChanged, on_status_changed)


def list_for(db: Session, user_id: uuid.UUID, page: PageParams) -> NotificationPage:
    items, total, unread = repository.list_for(db, user_id, offset=page.offset, limit=page.page_size)
    return NotificationPage(
        items=[NotificationOut.model_validate(n) for n in items],
        page=page.page,
        page_size=page.page_size,
        total=total,
        unread=unread,
    )


def mark_all_read(db: Session, user_id: uuid.UUID) -> None:
    repository.mark_all_read(db, user_id)
    db.commit()
