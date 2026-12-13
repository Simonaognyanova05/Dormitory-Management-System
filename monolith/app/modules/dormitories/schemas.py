import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.dormitories.models import PlacementStatus

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
RoomNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Capacity = Annotated[int, Field(ge=1, le=20)]


class DormitoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    address: Address | None = None


class DormitoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    address: Address | None = None


class RoomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: RoomNumber
    capacity: Capacity


class RoomUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: RoomNumber | None = None
    capacity: Capacity | None = None


class Occupancy(BaseModel):
    capacity: int
    occupied: int
    free: int


class RoomOut(Occupancy):
    id: uuid.UUID
    number: str


class DormitorySummary(Occupancy):
    id: uuid.UUID
    name: str
    address: str | None
    rooms: int


class DormitoryDetail(DormitorySummary):
    room_list: list[RoomOut]


class PlacementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: uuid.UUID
    room_id: uuid.UUID
    start_date: date


class MovePlacement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["move"]
    room_id: uuid.UUID
    date: date  # the old placement ends and the new one starts on this day


class EndPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["end"]
    end_date: date


PlacementChange = Annotated[MovePlacement | EndPlacement, Field(discriminator="action")]


class PlacementOut(BaseModel):
    id: uuid.UUID
    application_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    dormitory_id: uuid.UUID
    dormitory_name: str
    room_id: uuid.UUID
    room_number: str
    start_date: date
    end_date: date | None
    status: PlacementStatus
