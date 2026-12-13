import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, Index, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import now_column, fk, one_of, uuid_pk
from app.db import Base


class PlacementStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"


class Dormitory(Base):
    __tablename__ = "dormitories"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(100), unique=True)
    address: Mapped[str | None] = mapped_column(String(300))


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[uuid.UUID] = uuid_pk()
    dormitory_id: Mapped[uuid.UUID] = fk("dormitories.id")
    number: Mapped[str] = mapped_column(String(20))
    capacity: Mapped[int] = mapped_column(SmallInteger)

    __table_args__ = (
        UniqueConstraint("dormitory_id", "number"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
    )


class Placement(Base):
    __tablename__ = "placements"

    id: Mapped[uuid.UUID] = uuid_pk()
    application_id: Mapped[uuid.UUID] = fk("applications.id")
    student_id: Mapped[uuid.UUID] = fk("users.id")
    room_id: Mapped[uuid.UUID] = fk("rooms.id")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default=PlacementStatus.ACTIVE)
    created_at: Mapped[datetime] = now_column()

    __table_args__ = (
        one_of("status", PlacementStatus),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="dates_ordered"),
        Index(
            "uq_placements_active_student",
            "student_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_placements_active_room", "room_id", postgresql_where=text("status = 'active'")),
    )
