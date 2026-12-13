import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.dormitories.models import Dormitory, Placement, PlacementStatus, Room

# Dormitories and rooms


def list_dormitories(db: Session) -> list[Dormitory]:
    return list(db.scalars(select(Dormitory).order_by(Dormitory.name)))


def get_dormitory(db: Session, dormitory_id: uuid.UUID) -> Dormitory | None:
    return db.get(Dormitory, dormitory_id)


def add(db: Session, row: Dormitory | Room | Placement) -> None:
    db.add(row)
    db.flush()


def list_rooms(db: Session, dormitory_ids: list[uuid.UUID]) -> list[Room]:
    query = select(Room).where(Room.dormitory_id.in_(dormitory_ids)).order_by(Room.number)
    return list(db.scalars(query))


def get_room(db: Session, room_id: uuid.UUID, for_update: bool = False) -> Room | None:
    """With for_update, the room's row stays locked until commit: concurrent placements
    into the same room wait for each other (architecture 5.2, A1)."""
    query = select(Room).where(Room.id == room_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalars(query).first()


def occupied(db: Session, room_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Active placements per room. Occupancy is counted, never stored (NFR-06)."""
    query = (
        select(Placement.room_id, func.count())
        .where(Placement.room_id.in_(room_ids), Placement.status == PlacementStatus.ACTIVE)
        .group_by(Placement.room_id)
    )
    return {room_id: count for room_id, count in db.execute(query)}


# Placements


def get_placement(db: Session, placement_id: uuid.UUID, for_update: bool = False) -> Placement | None:
    query = select(Placement).where(Placement.id == placement_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalars(query).first()


def active_placement_of(db: Session, student_id: uuid.UUID) -> Placement | None:
    query = select(Placement).where(
        Placement.student_id == student_id, Placement.status == PlacementStatus.ACTIVE
    )
    return db.scalars(query).first()


def list_placements(
    db: Session,
    *,
    student_id: uuid.UUID | None = None,
    dormitory_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    application_id: uuid.UUID | None = None,
    active_only: bool = False,
) -> list[Placement]:
    query = select(Placement).join(Room, Room.id == Placement.room_id)
    if student_id is not None:
        query = query.where(Placement.student_id == student_id)
    if dormitory_id is not None:
        query = query.where(Room.dormitory_id == dormitory_id)
    if room_id is not None:
        query = query.where(Placement.room_id == room_id)
    if application_id is not None:
        query = query.where(Placement.application_id == application_id)
    if active_only:
        query = query.where(Placement.status == PlacementStatus.ACTIVE)
    return list(db.scalars(query.order_by(Placement.start_date.desc(), Placement.created_at.desc())))
