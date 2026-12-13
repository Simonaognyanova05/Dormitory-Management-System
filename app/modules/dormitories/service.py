"""Dormitories, rooms and placements (FR-28 to FR-30, AC-07)."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.common.errors import ApiError, Conflict, NotFound
from app.modules.applications import service as applications_service
from app.modules.applications.models import ApplicationStatus
from app.modules.dormitories import repository
from app.modules.dormitories.models import Dormitory, Placement, PlacementStatus, Room
from app.modules.dormitories.schemas import (
    DormitoryCreate,
    DormitoryDetail,
    DormitorySummary,
    DormitoryUpdate,
    PlacementCreate,
    PlacementOut,
    RoomCreate,
    RoomOut,
    RoomUpdate,
)
from app.modules.identity import service as identity_service
from app.modules.identity.models import Role, User


class RoomFull(Conflict):
    def __init__(self, room: Room, occupied: int) -> None:
        super().__init__(
            "room_full",
            f"Room {room.number} is full.",
            {"capacity": room.capacity, "occupied": occupied},
        )


def _student_already_placed() -> Conflict:
    return Conflict("student_already_placed", "The student already has an active placement.")


def _invalid_date(message: str) -> ApiError:
    return ApiError(422, "invalid_date", message)


def _not_in_future(on: date) -> None:
    """Ending or moving takes effect at once (occupancy counts active placements), so a future
    date would free the place too early. One day of slack covers the server's time zone."""
    if on > datetime.now(UTC).date() + timedelta(days=1):
        raise _invalid_date("Choose today or an earlier day; record the change when it happens.")


class DormitoryService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _save(self, conflict: Conflict, row: Dormitory | Room | Placement | None = None) -> None:
        """Add the row (if any) and commit. A unique constraint hit, at the flush or at the
        commit (two requests at once), becomes the given 409."""
        try:
            if row is not None:
                repository.add(self.db, row)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise conflict from None

    # Dormitories and rooms

    def _dormitory(self, dormitory_id: uuid.UUID) -> Dormitory:
        dormitory = repository.get_dormitory(self.db, dormitory_id)
        if dormitory is None:
            raise NotFound("Dormitory not found.")
        return dormitory

    def _room(self, dormitory_id: uuid.UUID, room_id: uuid.UUID, for_update: bool = False) -> Room:
        room = repository.get_room(self.db, room_id, for_update=for_update)
        if room is None or room.dormitory_id != dormitory_id:
            raise NotFound("Room not found.")
        return room

    def list_dormitories(self) -> list[DormitorySummary]:
        dormitories = repository.list_dormitories(self.db)
        rooms = self._rooms_out([d.id for d in dormitories])
        return [self._summary(d, rooms[d.id]) for d in dormitories]

    def get_dormitory(self, dormitory_id: uuid.UUID) -> DormitoryDetail:
        return self._detail(self._dormitory(dormitory_id))

    def create_dormitory(self, data: DormitoryCreate) -> DormitoryDetail:
        dormitory = Dormitory(name=data.name, address=data.address or None)
        self._save(_name_taken(), dormitory)
        return self._detail(dormitory)

    def update_dormitory(self, dormitory_id: uuid.UUID, data: DormitoryUpdate) -> DormitoryDetail:
        dormitory = self._dormitory(dormitory_id)
        for name, value in data.model_dump(exclude_unset=True).items():
            if name == "name" and value is None:
                raise ApiError(422, "validation_error", "Invalid input.",
                               {"fields": [{"field": "name", "message": "The name cannot be empty."}]})
            setattr(dormitory, name, value or None)
        self._save(_name_taken())
        return self._detail(dormitory)

    def add_room(self, dormitory_id: uuid.UUID, data: RoomCreate) -> RoomOut:
        self._dormitory(dormitory_id)
        room = Room(dormitory_id=dormitory_id, number=data.number, capacity=data.capacity)
        self._save(_room_exists(data.number), room)
        return self._room_out(room, 0)

    def update_room(self, dormitory_id: uuid.UUID, room_id: uuid.UUID, data: RoomUpdate) -> RoomOut:
        room = self._room(dormitory_id, room_id, for_update=True)
        occupied = repository.occupied(self.db, [room.id]).get(room.id, 0)
        if data.capacity is not None and data.capacity < occupied:
            raise Conflict(
                "capacity_below_occupancy",
                f"{occupied} students live in this room; the capacity cannot be lower.",
                {"occupied": occupied},
            )
        for name, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
            setattr(room, name, value)
        self._save(_room_exists(room.number))
        return self._room_out(room, occupied)

    # Placements

    def place(self, admin: User, data: PlacementCreate) -> PlacementOut:
        """Place the student of an approved application in a room (architecture 5.2, A1)."""
        room = repository.get_room(self.db, data.room_id, for_update=True)
        if room is None:
            raise NotFound("Room not found.")
        application = applications_service.ApplicationService(self.db).get_for(admin, data.application_id)
        if application.status != ApplicationStatus.APPROVED:
            raise Conflict(
                "application_not_approved",
                "Only an approved application can get a placement.",
                {"status": application.status},
            )
        if repository.active_placement_of(self.db, application.student_id) is not None:
            raise _student_already_placed()
        self._check_free(room)

        placement = Placement(
            application_id=application.id,
            student_id=application.student_id,
            room_id=room.id,
            start_date=data.start_date,
            status=PlacementStatus.ACTIVE,
        )
        self._save(_student_already_placed(), placement)
        return self._placements_out([placement])[0]

    def move(self, placement_id: uuid.UUID, room_id: uuid.UUID, on: date) -> PlacementOut:
        """End the placement and start a new one in another room, in one transaction."""
        placement = self._active_placement(placement_id)
        if on < placement.start_date:
            raise _invalid_date("The move cannot be before the placement started.")
        _not_in_future(on)
        if room_id == placement.room_id:
            raise Conflict("same_room", "The student already lives in this room.")
        room = repository.get_room(self.db, room_id, for_update=True)
        if room is None:
            raise NotFound("Room not found.")
        self._check_free(room)

        placement.status = PlacementStatus.ENDED
        placement.end_date = on
        self.db.flush()  # frees the student's "one active placement" slot first
        new = Placement(
            application_id=placement.application_id,
            student_id=placement.student_id,
            room_id=room.id,
            start_date=on,
            status=PlacementStatus.ACTIVE,
        )
        self._save(_student_already_placed(), new)
        return self._placements_out([new])[0]

    def end(self, placement_id: uuid.UUID, on: date) -> PlacementOut:
        placement = self._active_placement(placement_id)
        if on < placement.start_date:
            raise _invalid_date("The end date cannot be before the start date.")
        _not_in_future(on)
        placement.status = PlacementStatus.ENDED
        placement.end_date = on
        self.db.commit()
        return self._placements_out([placement])[0]

    def list_placements(
        self,
        actor: User,
        dormitory_id: uuid.UUID | None = None,
        room_id: uuid.UUID | None = None,
        application_id: uuid.UUID | None = None,
        active_only: bool = False,
    ) -> list[PlacementOut]:
        """Admins see all placements, with filters; a student sees their own."""
        student_id = None if actor.role == Role.ADMIN else actor.id
        rows = repository.list_placements(
            self.db,
            student_id=student_id,
            dormitory_id=dormitory_id,
            room_id=room_id,
            application_id=application_id,
            active_only=active_only,
        )
        return self._placements_out(rows)

    def _active_placement(self, placement_id: uuid.UUID) -> Placement:
        placement = repository.get_placement(self.db, placement_id, for_update=True)
        if placement is None:
            raise NotFound("Placement not found.")
        if placement.status != PlacementStatus.ACTIVE:
            raise Conflict("placement_ended", "This placement has already ended.")
        return placement

    def _check_free(self, room: Room) -> None:
        """Call with the room locked, so the count cannot change before the insert."""
        occupied = repository.occupied(self.db, [room.id]).get(room.id, 0)
        if occupied >= room.capacity:
            raise RoomFull(room, occupied)

    # Views

    def _room_out(self, room: Room, occupied: int) -> RoomOut:
        return RoomOut(
            id=room.id,
            number=room.number,
            capacity=room.capacity,
            occupied=occupied,
            free=room.capacity - occupied,
        )

    def _rooms_out(self, dormitory_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[RoomOut]]:
        rooms = repository.list_rooms(self.db, dormitory_ids)
        occupied = repository.occupied(self.db, [r.id for r in rooms])
        by_dormitory: dict[uuid.UUID, list[RoomOut]] = {i: [] for i in dormitory_ids}
        for room in rooms:
            by_dormitory[room.dormitory_id].append(self._room_out(room, occupied.get(room.id, 0)))
        return by_dormitory

    def _summary(self, dormitory: Dormitory, rooms: list[RoomOut]) -> DormitorySummary:
        capacity = sum(r.capacity for r in rooms)
        occupied = sum(r.occupied for r in rooms)
        return DormitorySummary(
            id=dormitory.id,
            name=dormitory.name,
            address=dormitory.address,
            rooms=len(rooms),
            capacity=capacity,
            occupied=occupied,
            free=capacity - occupied,
        )

    def _detail(self, dormitory: Dormitory) -> DormitoryDetail:
        rooms = self._rooms_out([dormitory.id])[dormitory.id]
        return DormitoryDetail(**self._summary(dormitory, rooms).model_dump(), room_list=rooms)

    def _placements_out(self, placements: list[Placement]) -> list[PlacementOut]:
        users = identity_service.get_users(self.db, [p.student_id for p in placements])
        rooms = {r.id: r for r in (repository.get_room(self.db, i) for i in {p.room_id for p in placements})}
        dormitories = {d: repository.get_dormitory(self.db, d) for d in {r.dormitory_id for r in rooms.values()}}
        return [
            PlacementOut(
                id=p.id,
                application_id=p.application_id,
                student_id=p.student_id,
                student_name=users[p.student_id].full_name,
                dormitory_id=rooms[p.room_id].dormitory_id,
                dormitory_name=dormitories[rooms[p.room_id].dormitory_id].name,
                room_id=p.room_id,
                room_number=rooms[p.room_id].number,
                start_date=p.start_date,
                end_date=p.end_date,
                status=p.status,
            )
            for p in placements
        ]


def _name_taken() -> Conflict:
    return Conflict("name_taken", "A dormitory with this name already exists.")


def _room_exists(number: str) -> Conflict:
    return Conflict("room_exists", f"Room {number} already exists in this dormitory.")
