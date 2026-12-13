import uuid
from datetime import datetime

from sqlalchemy import delete, func, or_, select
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


def get_users_by_ids(db: Session, user_ids: list[uuid.UUID]) -> list[User]:
    if not user_ids:
        return []
    return list(db.scalars(select(User).where(User.id.in_(user_ids))))


# Student profiles


def get_student_profile(db: Session, user_id: uuid.UUID) -> StudentProfile | None:
    return db.get(StudentProfile, user_id)


def add_student_profile(db: Session, profile: StudentProfile) -> None:
    """Save a new profile. The caller commits."""
    db.add(profile)


def search_student_ids(db: Session, text: str) -> list[uuid.UUID]:
    """Ids of students whose name, email or faculty number contains the text."""
    text = text.lower()
    query = (
        select(User.id)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .where(User.role == Role.STUDENT)
        .where(
            or_(
                func.lower(User.full_name).contains(text, autoescape=True),
                func.lower(User.email).contains(text, autoescape=True),
                func.lower(StudentProfile.faculty_number).contains(text, autoescape=True),
            )
        )
    )
    return list(db.scalars(query))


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


def delete_expired_sessions(db: Session, user_id: uuid.UUID, now: datetime) -> None:
    """Remove a user's sessions that have expired. The caller commits."""
    db.execute(
        delete(UserSession).where(UserSession.user_id == user_id, UserSession.expires_at <= now)
    )
