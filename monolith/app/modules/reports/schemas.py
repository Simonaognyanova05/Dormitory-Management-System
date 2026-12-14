from datetime import date

from pydantic import BaseModel

from app.modules.applications.models import ApplicationStatus
from app.modules.dormitories.schemas import DormitorySummary, Occupancy


class StatusCount(BaseModel):
    status: ApplicationStatus
    count: int


class ApplicationsByStatus(BaseModel):
    created_from: date | None
    created_to: date | None
    total: int
    statuses: list[StatusCount]


class OccupancyReport(BaseModel):
    totals: Occupancy
    dormitories: list[DormitorySummary]
