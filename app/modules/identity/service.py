from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import ApiError, Conflict, NotFound
from app.config import get_settings
from app.modules.identity import rate_limit, repository
from app.modules.identity.models import Role, User, UserSession
from app.modules.identity.schemas import LoginRequest, RegisterRequest
from app.modules.identity.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)


@dataclass
class LoginResult:
    user: User
    session_token: str  # goes into the HttpOnly cookie
    csrf_token: str  # the browser sends it back in the X-CSRFToken header


class InvalidCredentials(ApiError):
    def __init__(self) -> None:
        super().__init__(401, "invalid_credentials", "Wrong email or password.")


def register(db: Session, data: RegisterRequest) -> User:
    """Create a student account. Raises 409 email_taken if the email is used."""
    email = data.email.lower()
    if repository.get_user_by_email(db, email) is not None:
        raise Conflict("email_taken", "This email is already registered.")

    user = repository.create_student(
        db,
        email=email,
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
    )
    try:
        db.commit()
    except IntegrityError:
        # Two registrations with the same email at the same moment.
        db.rollback()
        raise Conflict("email_taken", "This email is already registered.") from None
    return user


def create_admin(db: Session, data: RegisterRequest, can_view_medical: bool = False) -> User:
    """Create an admin account (command line only). Raises 409 if the email is used."""
    email = data.email.lower()
    if repository.get_user_by_email(db, email) is not None:
        raise Conflict("email_taken", "This email is already registered.")
    user = repository.create_admin(
        db,
        email=email,
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        can_view_medical=can_view_medical,
    )
    db.commit()
    return user


def make_admin(db: Session, email: str, can_view_medical: bool = False) -> User:
    """Turn an existing user into an admin (command line only)."""
    user = repository.get_user_by_email(db, email)
    if user is None:
        raise NotFound("No user with this email.")
    user.role = Role.ADMIN
    user.can_view_medical = can_view_medical
    db.commit()
    return user


def login(db: Session, data: LoginRequest, client_ip: str) -> LoginResult:
    """Check email and password and start a new session.

    Raises 401 if they are wrong and 429 after too many failed attempts.
    """
    email_key = data.email.lower()
    rate_limit.by_email.check(email_key)
    rate_limit.by_ip.check(client_ip)

    user = repository.get_user_by_email(db, data.email)
    if user is None:
        verify_password(DUMMY_PASSWORD_HASH, data.password)  # same time as a real check
        ok = False
    else:
        ok = verify_password(user.password_hash, data.password) and user.is_active

    if not ok:
        rate_limit.by_email.add_failure(email_key)
        rate_limit.by_ip.add_failure(client_ip)
        raise InvalidCredentials()
    rate_limit.by_email.reset(email_key)

    session_token = new_token()
    csrf_token = new_token()
    ttl = timedelta(hours=get_settings().session_ttl_hours)
    repository.create_session(
        db,
        user_id=user.id,
        token_hash=hash_token(session_token),
        csrf_token=csrf_token,
        expires_at=datetime.now(UTC) + ttl,
    )
    db.commit()
    return LoginResult(user=user, session_token=session_token, csrf_token=csrf_token)


def logout(db: Session, session: UserSession) -> None:
    """End the given session."""
    repository.delete_session(db, session.id)
    db.commit()


def get_active_session(db: Session, session_token: str) -> tuple[User, UserSession] | None:
    """Return the user and session for a cookie value, or None if it is not valid."""
    session = repository.get_session_by_token_hash(db, hash_token(session_token))
    if session is None or session.expires_at <= datetime.now(UTC):
        return None
    user = repository.get_user_by_id(db, session.user_id)
    if user is None or not user.is_active:
        return None
    return user, session
