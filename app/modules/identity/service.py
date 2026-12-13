import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import ApiError, Conflict, NotFound
from app.config import get_settings
from app.modules.identity import rate_limit, repository
from app.modules.identity.models import Role, StudentProfile, User, UserSession
from app.modules.identity.schemas import LoginRequest, RegisterRequest
from app.modules.identity.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)


PROFILE_FIELDS = ("faculty_number", "specialty", "course", "permanent_address")


@dataclass
class LoginResult:
    user: User
    session_token: str  # goes into the HttpOnly cookie
    csrf_token: str  # the browser sends it back in the X-CSRFToken header


class InvalidCredentials(ApiError):
    def __init__(self) -> None:
        super().__init__(401, "invalid_credentials", "Wrong email or password.")


def register(db: Session, data: RegisterRequest, client_ip: str) -> User:
    """Create a student account.

    Raises 409 email_taken if the email is used, and 429 after too many
    registrations from one address.
    """
    rate_limit.registrations_by_ip.record(client_ip)
    email = data.email.lower()
    if repository.get_user_by_email(db, email) is not None:
        raise Conflict("email_taken", "This email is already registered.")

    password_hash = hash_password(data.password)
    try:
        user = repository.create_student(
            db, email=email, password_hash=password_hash, full_name=data.full_name
        )
        db.commit()
    except IntegrityError:
        # Two registrations with the same email at the same moment (raised at the flush).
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
        full_name=data.full_name,
        can_view_medical=can_view_medical,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("email_taken", "This email is already registered.") from None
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
    # Count the attempt before the slow password check, so parallel requests are counted too.
    ip_attempt = rate_limit.by_ip.record(client_ip)
    try:
        email_attempt = rate_limit.by_email.record(email_key)
    except rate_limit.TooManyAttempts:
        rate_limit.by_ip.forgive(client_ip, ip_attempt)
        raise

    try:
        user = repository.get_user_by_email(db, data.email)
        if user is None:
            verify_password(DUMMY_PASSWORD_HASH, data.password)  # same time as a real check
            ok = False
        else:
            ok = verify_password(user.password_hash, data.password) and user.is_active
    except Exception:
        # Not a wrong password (e.g. the database is down): do not count it against anyone.
        rate_limit.by_email.forgive(email_key, email_attempt)
        rate_limit.by_ip.forgive(client_ip, ip_attempt)
        raise

    if not ok:
        raise InvalidCredentials()  # the attempts recorded above stay counted
    rate_limit.by_email.reset(email_key)
    rate_limit.by_ip.forgive(client_ip, ip_attempt)

    now = datetime.now(UTC)
    repository.delete_expired_sessions(db, user.id, now)
    session_token = new_token()
    csrf_token = new_token()
    ttl = timedelta(hours=get_settings().session_ttl_hours)
    repository.create_session(
        db,
        user_id=user.id,
        token_hash=hash_token(session_token),
        csrf_token=csrf_token,
        expires_at=now + ttl,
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


def get_users(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, User]:
    """Users by id, for showing who an application belongs to."""
    return {user.id: user for user in repository.get_users_by_ids(db, list(set(user_ids)))}


def get_student_details(db: Session, user_id: uuid.UUID) -> tuple[User, StudentProfile]:
    """The student and their profile (an empty, unsaved one if there is none yet)."""
    user = repository.get_user_by_id(db, user_id)
    if user is None:
        raise NotFound("No such user.")
    profile = repository.get_student_profile(db, user_id)
    return user, profile or StudentProfile(user_id=user_id)


def update_student_details(
    db: Session, user_id: uuid.UUID, changes: dict[str, object]
) -> tuple[User, StudentProfile]:
    """Change the student's phone, full name and profile fields. The caller commits.

    Only the keys present in `changes` are changed; a value of None clears it.
    """
    user = repository.get_user_by_id(db, user_id)
    if user is None:
        raise NotFound("No such user.")
    profile = repository.get_student_profile(db, user_id)
    if profile is None:
        profile = StudentProfile(user_id=user_id)
        repository.add_student_profile(db, profile)
    for name, value in changes.items():
        if name in ("full_name", "phone"):
            setattr(user, name, value)
        elif name in PROFILE_FIELDS:
            setattr(profile, name, value)
        else:
            raise ValueError(f"Unknown student field: {name}")
    return user, profile


def find_student_ids(db: Session, text: str) -> list[uuid.UUID]:
    """Ids of students whose name, email or faculty number contains the text."""
    return repository.search_student_ids(db, text.strip())
