import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.notifications.models import Notification


def add(db: Session, notification: Notification) -> None:
    db.add(notification)


def list_for(
    db: Session, recipient_id: uuid.UUID, *, offset: int, limit: int
) -> tuple[list[Notification], int, int]:
    """One page, newest first, the total and the unread count."""
    mine = Notification.recipient_id == recipient_id
    total = db.scalar(select(func.count()).where(mine)) or 0
    unread = db.scalar(select(func.count()).where(mine, Notification.read_at.is_(None))) or 0
    query = (
        select(Notification)
        .where(mine)
        .order_by(Notification.created_at.desc(), Notification.id)
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(query)), total, unread


def mark_all_read(db: Session, recipient_id: uuid.UUID) -> None:
    db.execute(
        update(Notification)
        .where(Notification.recipient_id == recipient_id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
