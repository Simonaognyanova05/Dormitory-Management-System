"""Tests for dormitories, rooms and placements. No database: the repository, the
applications service and the identity service are replaced by in-memory fakes.
The row lock against two placements at once is checked against the real database."""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.common.errors import ApiError
from app.modules.applications import service as applications_service
from app.modules.applications.models import Application, ApplicationStatus
from app.modules.dormitories import repository
from app.modules.dormitories import service as dormitories_service
from app.modules.dormitories.models import Dormitory, Placement, PlacementStatus, Room
from app.modules.dormitories.schemas import DormitoryCreate, PlacementCreate, RoomCreate, RoomUpdate
from app.modules.dormitories.service import DormitoryService
from app.modules.identity.models import Role, User

S = ApplicationStatus


class FakeDb:
    def commit(self): ...

    def rollback(self): ...

    def flush(self): ...


class Store:
    def __init__(self) -> None:
        self.dormitories: dict[uuid.UUID, Dormitory] = {}
        self.rooms: dict[uuid.UUID, Room] = {}
        self.placements: list[Placement] = []
        self.applications: dict[uuid.UUID, Application] = {}
        self.users: dict[uuid.UUID, User] = {}

    # repository

    def list_dormitories(self, db):
        return sorted(self.dormitories.values(), key=lambda d: d.name)

    def get_dormitory(self, db, dormitory_id):
        return self.dormitories.get(dormitory_id)

    def add(self, db, row):
        row.id = row.id or uuid.uuid4()
        if isinstance(row, Dormitory):
            self.dormitories[row.id] = row
        elif isinstance(row, Room):
            self.rooms[row.id] = row
        else:
            self.placements.append(row)

    def list_rooms(self, db, dormitory_ids):
        return sorted((r for r in self.rooms.values() if r.dormitory_id in dormitory_ids), key=lambda r: r.number)

    def get_room(self, db, room_id, for_update=False):
        return self.rooms.get(room_id)

    def occupied(self, db, room_ids):
        counts = {}
        for p in self.placements:
            if p.room_id in room_ids and p.status == PlacementStatus.ACTIVE:
                counts[p.room_id] = counts.get(p.room_id, 0) + 1
        return counts

    def get_placement(self, db, placement_id, for_update=False):
        return next((p for p in self.placements if p.id == placement_id), None)

    def active_placement_of(self, db, student_id):
        return next((p for p in self.placements
                     if p.student_id == student_id and p.status == PlacementStatus.ACTIVE), None)

    def list_placements(self, db, *, student_id=None, dormitory_id=None, room_id=None,
                        application_id=None, active_only=False):
        return [p for p in self.placements
                if (student_id is None or p.student_id == student_id)
                and (room_id is None or p.room_id == room_id)
                and (dormitory_id is None or self.rooms[p.room_id].dormitory_id == dormitory_id)
                and (application_id is None or p.application_id == application_id)
                and (not active_only or p.status == PlacementStatus.ACTIVE)]

    # helpers

    def student_with_application(self, name: str, status: S = S.APPROVED) -> Application:
        user = User(id=uuid.uuid4(), email=f"{name}@example.com", full_name=name, role=Role.STUDENT)
        self.users[user.id] = user
        application = Application(id=uuid.uuid4(), student_id=user.id, status=status)
        self.applications[application.id] = application
        return application


@pytest.fixture
def store(monkeypatch) -> Store:
    fake = Store()
    for name in ("list_dormitories", "get_dormitory", "add", "list_rooms", "get_room", "occupied",
                 "get_placement", "active_placement_of", "list_placements"):
        monkeypatch.setattr(repository, name, getattr(fake, name))

    class FakeApplications:
        def __init__(self, db): ...

        def get_for(self, actor, application_id):
            from app.common.errors import NotFound
            if application_id not in fake.applications:
                raise NotFound("Application not found.")
            return fake.applications[application_id]

    monkeypatch.setattr(applications_service, "ApplicationService", FakeApplications)
    monkeypatch.setattr(dormitories_service.identity_service, "get_users",
                        lambda db, ids: {i: fake.users[i] for i in ids})
    return fake


@pytest.fixture
def service(store) -> DormitoryService:
    return DormitoryService(FakeDb())


ADMIN = User(id=uuid.uuid4(), email="admin@example.com", full_name="Admin", role=Role.ADMIN)
START = date(2026, 9, 15)


def make_room(service, capacity=2, number="101", dormitory="Block 1"):
    existing = next((d for d in service.list_dormitories() if d.name == dormitory), None)
    dormitory_id = existing.id if existing else service.create_dormitory(DormitoryCreate(name=dormitory)).id
    return dormitory_id, service.add_room(dormitory_id, RoomCreate(number=number, capacity=capacity))


def place(service, application, room, on=START):
    return service.place(ADMIN, PlacementCreate(application_id=application.id, room_id=room.id, start_date=on))


def code_of(call) -> tuple[int, str]:
    with pytest.raises(ApiError) as caught:
        call()
    return caught.value.status_code, caught.value.code


# Occupancy


def test_occupancy_is_counted_from_active_placements(service, store):
    dormitory_id, room = make_room(service, capacity=3)
    make_room(service, capacity=2, number="102")
    place(service, store.student_with_application("ana"), room)
    place(service, store.student_with_application("boris"), room)

    detail = service.get_dormitory(dormitory_id)

    assert (detail.rooms, detail.capacity, detail.occupied, detail.free) == (2, 5, 2, 3)
    assert {(r.number, r.occupied, r.free) for r in detail.room_list} == {("101", 2, 1), ("102", 0, 2)}


# Placing (A1)


def test_full_room_is_refused(service, store):
    _, room = make_room(service, capacity=1)
    place(service, store.student_with_application("ana"), room)

    status, code = code_of(lambda: place(service, store.student_with_application("boris"), room))

    assert (status, code) == (409, "room_full")
    assert len(store.placements) == 1


def test_only_approved_applications_get_a_place(service, store):
    _, room = make_room(service)

    assert code_of(lambda: place(service, store.student_with_application("ana", S.UNDER_REVIEW), room)) == (
        409, "application_not_approved")


def test_same_student_placed_twice_at_once_is_409_not_500(service, store, monkeypatch):
    # The other request committed first: the unique index fires at this request's flush.
    _, room = make_room(service)

    def add(db, row):
        raise IntegrityError("INSERT", {}, Exception("uq_placements_active_student"))

    monkeypatch.setattr(repository, "add", add)
    assert code_of(lambda: place(service, store.student_with_application("ana"), room)) == (
        409, "student_already_placed")


def test_a_student_has_at_most_one_active_placement(service, store):
    _, room = make_room(service, capacity=4)
    application = store.student_with_application("ana")
    place(service, application, room)

    assert code_of(lambda: place(service, application, room)) == (409, "student_already_placed")


def test_unknown_room_or_application_is_404(service, store):
    _, room = make_room(service)
    application = store.student_with_application("ana")

    assert code_of(lambda: place(service, application, Room(id=uuid.uuid4())))[0] == 404
    assert code_of(lambda: place(service, Application(id=uuid.uuid4()), room))[0] == 404


# Moving and ending


def test_move_ends_the_old_placement_and_starts_a_new_one(service, store):
    _, old_room = make_room(service, number="101")
    _, new_room = make_room(service, number="102")
    first = place(service, store.student_with_application("ana"), old_room)

    moved = service.move(first.id, new_room.id, date(2026, 10, 1))

    old = store.get_placement(None, first.id)
    assert (old.status, old.end_date) == (PlacementStatus.ENDED, date(2026, 10, 1))
    assert (moved.room_number, moved.start_date, moved.status) == ("102", date(2026, 10, 1), "active")
    assert store.occupied(None, [old_room.id, new_room.id]) == {new_room.id: 1}


def test_move_into_a_full_room_changes_nothing(service, store):
    _, old_room = make_room(service, number="101")
    _, full_room = make_room(service, capacity=1, number="102")
    place(service, store.student_with_application("boris"), full_room)
    first = place(service, store.student_with_application("ana"), old_room)

    assert code_of(lambda: service.move(first.id, full_room.id, date(2026, 10, 1))) == (409, "room_full")
    assert store.get_placement(None, first.id).status == PlacementStatus.ACTIVE


def test_move_and_end_check_dates_and_state(service, store):
    _, room = make_room(service, number="101")
    _, other = make_room(service, number="102")
    placement = place(service, store.student_with_application("ana"), room)

    assert code_of(lambda: service.move(placement.id, other.id, date(2026, 9, 1)))[1] == "invalid_date"
    assert code_of(lambda: service.move(placement.id, room.id, date(2026, 10, 1)))[1] == "same_room"
    assert code_of(lambda: service.end(placement.id, date(2026, 9, 1)))[1] == "invalid_date"

    ended = service.end(placement.id, date(2026, 11, 30))
    assert (ended.status, ended.end_date) == ("ended", date(2026, 11, 30))
    assert code_of(lambda: service.end(placement.id, date(2026, 12, 1)))[1] == "placement_ended"


def test_end_or_move_cannot_be_dated_in_the_future(service, store):
    # It would free the place at once, while the student still lives there.
    _, room = make_room(service, number="101")
    _, other = make_room(service, number="102")
    placement = place(service, store.student_with_application("ana"), room)
    later = date.today() + timedelta(days=30)

    assert code_of(lambda: service.end(placement.id, later)) == (422, "invalid_date")
    assert code_of(lambda: service.move(placement.id, other.id, later)) == (422, "invalid_date")


def test_ended_placement_frees_the_place(service, store):
    _, room = make_room(service, capacity=1)
    first = place(service, store.student_with_application("ana"), room)
    service.end(first.id, date(2026, 10, 31))

    assert place(service, store.student_with_application("boris"), room).status == "active"


# Rooms


def test_capacity_cannot_drop_below_the_students_living_there(service, store):
    dormitory_id, room = make_room(service, capacity=3)
    place(service, store.student_with_application("ana"), room)
    place(service, store.student_with_application("boris"), room)

    assert code_of(lambda: service.update_room(dormitory_id, room.id, RoomUpdate(capacity=1))) == (
        409, "capacity_below_occupancy")
    assert service.update_room(dormitory_id, room.id, RoomUpdate(capacity=2)).free == 0


def test_room_of_another_dormitory_is_404(service, store):
    _, room = make_room(service, dormitory="Block 1")
    other_id, _ = make_room(service, dormitory="Block 2", number="201")

    assert code_of(lambda: service.update_room(other_id, room.id, RoomUpdate(capacity=5)))[0] == 404


# Who sees placements


def test_student_sees_only_own_placements(service, store):
    _, room = make_room(service, capacity=2)
    ana = store.student_with_application("ana")
    place(service, ana, room)
    place(service, store.student_with_application("boris"), room)
    student = store.users[ana.student_id]

    assert [p.student_name for p in service.list_placements(student)] == ["ana"]
    assert len(service.list_placements(ADMIN)) == 2
