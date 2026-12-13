import secrets
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.common.errors import ApiError
from app.config import get_settings
from app.db import get_db
from app.modules.identity import service
from app.modules.identity.models import Role, User, UserSession

DbSession = Annotated[Session, Depends(get_db)]

# Requests that only read data. All others change data and need the CSRF token.
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "X-CSRFToken"


class NotAuthenticated(ApiError):
    def __init__(self) -> None:
        super().__init__(401, "unauthorized", "You must be logged in.")


class Forbidden(ApiError):
    def __init__(self, code: str = "forbidden", message: str = "You are not allowed to do this.") -> None:
        super().__init__(403, code, message)


@dataclass
class CurrentUser:
    user: User
    session: UserSession


def get_current_user(request: Request, db: DbSession) -> CurrentUser:
    """Find who is logged in from the session cookie. Raises 401 if nobody is."""
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        raise NotAuthenticated()
    found = service.get_active_session(db, token)
    if found is None:
        raise NotAuthenticated()
    user, session = found

    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        # Compare bytes: compare_digest raises TypeError for non-ASCII str.
        if not secrets.compare_digest(sent.encode(), session.csrf_token.encode()):
            raise Forbidden("csrf_failed", "Missing or wrong CSRF token.")

    return CurrentUser(user=user, session=session)


def require_admin(current: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    """Allow only admins. Raises 403 for students."""
    if current.user.role != Role.ADMIN:
        raise Forbidden()
    return current


def require_medical_access(current: Annotated[CurrentUser, Depends(require_admin)]) -> CurrentUser:
    """Allow only admins who may see medical documents (can_view_medical)."""
    if not current.user.can_view_medical:
        raise Forbidden()
    return current


# Use in any router, for example: def endpoint(current: LoggedIn): ...
LoggedIn = Annotated[CurrentUser, Depends(get_current_user)]
AdminOnly = Annotated[CurrentUser, Depends(require_admin)]
MedicalAccess = Annotated[CurrentUser, Depends(require_medical_access)]
