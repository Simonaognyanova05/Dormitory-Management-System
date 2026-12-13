import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import now_column, fk, one_of, updated_column, uuid_pk
from app.db import Base


class Role(StrEnum):
    STUDENT = "student"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    role: Mapped[str] = mapped_column(String(16), default=Role.STUDENT)
    can_view_medical: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = now_column()
    updated_at: Mapped[datetime] = updated_column()

    __table_args__ = (
        Index("uq_users_email_lower", func.lower(email), unique=True),
        one_of("role", Role),
        CheckConstraint("NOT can_view_medical OR role = 'admin'", name="medical_admin_only"),
    )


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE", primary_key=True)
    faculty_number: Mapped[str | None] = mapped_column(String(12), unique=True)
    specialty: Mapped[str | None] = mapped_column(String(200))
    course: Mapped[int | None] = mapped_column(SmallInteger)
    permanent_address: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = updated_column()

    __table_args__ = (CheckConstraint("course BETWEEN 1 AND 6", name="course_range"),)


class UserSession(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = now_column()
    last_seen_at: Mapped[datetime] = now_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
