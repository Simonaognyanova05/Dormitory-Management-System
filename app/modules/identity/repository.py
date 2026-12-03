import uuid
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.identity.models import Role, StudentProfile, User, UserSession

# Users


def get_user_by_email(db: Session, email: str) -> User | None:
    """Find a user by email, ignoring upper/lower case."""
    query = select(User).where(func.lower(User.email) == email.lower())
    return db.scalars(query).first()


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def create_student(db: Session, email: str, password_hash: str, full_name: str) -> User:
    """Add a new student and an empty student profile. The caller commits."""
    user = User(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
        role=Role.STUDENT,
    )
    db.add(user)
    db.flush()  # gets user.id from the database
    db.add(StudentProfile(user_id=user.id))
    return user


def create_admin(
    db: Session, email: str, password_hash: str, full_name: str, can_view_medical: bool
) -> User:
    """Add a new admin. Only used from the command line, never from the website."""
    user = User(
        email=email,
        password_hash=password_hash,
        full_name=full_name,
        role=Role.ADMIN,
        can_view_medical=can_view_medical,
    )
    db.add(user)
    return user


# Sessions


def create_session(
    db: Session,
    user_id: uuid.UUID,
    token_hash: str,
    csrf_token: str,
    expires_at: datetime,
) -> UserSession:
    """Add a login session. The caller commits."""
    session = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.add(session)
    return session


def get_session_by_token_hash(db: Session, token_hash: str) -> UserSession | None:
    query = select(UserSession).where(UserSession.token_hash == token_hash)
    return db.scalars(query).first()


def delete_session(db: Session, session_id: uuid.UUID) -> None:
    """Remove a login session. The caller commits."""
    db.execute(delete(UserSession).where(UserSession.id == session_id))
