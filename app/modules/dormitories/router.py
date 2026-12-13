import uuid

from fastapi import APIRouter, status

from app.modules.dormitories.schemas import (
    DormitoryCreate,
    DormitoryDetail,
    DormitorySummary,
    DormitoryUpdate,
    EndPlacement,
    PlacementChange,
    PlacementCreate,
    PlacementOut,
    RoomCreate,
    RoomOut,
    RoomUpdate,
)
from app.modules.dormitories.service import DormitoryService
from app.modules.identity.dependencies import AdminOnly, DbSession, LoggedIn

router = APIRouter(tags=["dormitories"])

ERRORS = {
    401: {"description": "Not logged in"},
    403: {"description": "Admins only, or wrong CSRF token"},
    404: {"description": "Not found"},
}


@router.get("/dormitories", response_model=list[DormitorySummary], responses=ERRORS)
def list_dormitories(current: AdminOnly, db: DbSession):
    """Every dormitory with its capacity, occupied and free places (FR-32)."""
    return DormitoryService(db).list_dormitories()


@router.post(
    "/dormitories",
    status_code=status.HTTP_201_CREATED,
    response_model=DormitoryDetail,
    responses={**ERRORS, 409: {"description": "name_taken"}},
)
def create_dormitory(data: DormitoryCreate, current: AdminOnly, db: DbSession):
    return DormitoryService(db).create_dormitory(data)


@router.get("/dormitories/{dormitory_id}", response_model=DormitoryDetail, responses=ERRORS)
def get_dormitory(dormitory_id: uuid.UUID, current: AdminOnly, db: DbSession):
    """The dormitory and its rooms, with occupancy."""
    return DormitoryService(db).get_dormitory(dormitory_id)


@router.patch(
    "/dormitories/{dormitory_id}",
    response_model=DormitoryDetail,
    responses={**ERRORS, 409: {"description": "name_taken"}},
)
def update_dormitory(dormitory_id: uuid.UUID, data: DormitoryUpdate, current: AdminOnly, db: DbSession):
    return DormitoryService(db).update_dormitory(dormitory_id, data)


@router.post(
    "/dormitories/{dormitory_id}/rooms",
    status_code=status.HTTP_201_CREATED,
    response_model=RoomOut,
    responses={**ERRORS, 409: {"description": "room_exists"}},
)
def add_room(dormitory_id: uuid.UUID, data: RoomCreate, current: AdminOnly, db: DbSession):
    return DormitoryService(db).add_room(dormitory_id, data)


@router.patch(
    "/dormitories/{dormitory_id}/rooms/{room_id}",
    response_model=RoomOut,
    responses={**ERRORS, 409: {"description": "room_exists or capacity_below_occupancy"}},
)
def update_room(
    dormitory_id: uuid.UUID, room_id: uuid.UUID, data: RoomUpdate, current: AdminOnly, db: DbSession
):
    return DormitoryService(db).update_room(dormitory_id, room_id, data)


@router.get("/placements", response_model=list[PlacementOut], responses=ERRORS)
def list_placements(
    current: LoggedIn,
    db: DbSession,
    dormitory_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    application_id: uuid.UUID | None = None,
    active_only: bool = False,
):
    """Admins: all placements, with filters. Students: their own."""
    return DormitoryService(db).list_placements(
        current.user, dormitory_id, room_id, application_id, active_only
    )


@router.post(
    "/placements",
    status_code=status.HTTP_201_CREATED,
    response_model=PlacementOut,
    responses={
        **ERRORS,
        409: {"description": "room_full, student_already_placed or application_not_approved"},
    },
)
def create_placement(data: PlacementCreate, current: AdminOnly, db: DbSession):
    """Place the student of an approved application; refused when the room is full (AC-07)."""
    return DormitoryService(db).place(current.user, data)


@router.patch(
    "/placements/{placement_id}",
    response_model=PlacementOut,
    responses={**ERRORS, 409: {"description": "room_full, same_room or placement_ended"}, 422: {}},
)
def change_placement(placement_id: uuid.UUID, data: PlacementChange, current: AdminOnly, db: DbSession):
    """Move the student to another room, or end the placement."""
    service = DormitoryService(db)
    if isinstance(data, EndPlacement):
        return service.end(placement_id, data.end_date)
    return service.move(placement_id, data.room_id, data.date)
