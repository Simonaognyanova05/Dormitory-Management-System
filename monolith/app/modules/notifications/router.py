from fastapi import APIRouter, status

from app.common.pagination import Pagination
from app.modules.identity.dependencies import DbSession, LoggedIn
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationPage

router = APIRouter(prefix="/notifications", tags=["notifications"])

ERRORS = {
    401: {"description": "Not logged in"},
    403: {"description": "Wrong CSRF token"},
}


@router.get("", response_model=NotificationPage, responses=ERRORS)
def list_notifications(current: LoggedIn, db: DbSession, page: Pagination):
    """The user's own notifications, newest first, and how many are unread (FR-33)."""
    return service.list_for(db, current.user.id, page)


@router.post("/read", status_code=status.HTTP_204_NO_CONTENT, responses=ERRORS)
def mark_all_read(current: LoggedIn, db: DbSession):
    service.mark_all_read(db, current.user.id)
