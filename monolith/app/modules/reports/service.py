"""Read-only reports (FR-31, FR-32)."""

from datetime import date

from sqlalchemy.orm import Session

from app.common.errors import ApiError
from app.modules.applications import service as applications_service
from app.modules.dormitories.schemas import Occupancy
from app.modules.dormitories.service import DormitoryService
from app.modules.reports.schemas import ApplicationsByStatus, OccupancyReport, StatusCount


def applications_by_status(
    db: Session, created_from: date | None, created_to: date | None
) -> ApplicationsByStatus:
    if created_from and created_to and created_from > created_to:
        raise ApiError(422, "invalid_period", "The start date is after the end date.")
    counts = applications_service.count_by_status(db, created_from, created_to)
    return ApplicationsByStatus(
        created_from=created_from,
        created_to=created_to,
        total=sum(counts.values()),
        statuses=[StatusCount(status=s, count=c) for s, c in counts.items()],
    )


def occupancy(db: Session) -> OccupancyReport:
    dormitories = DormitoryService(db).list_dormitories()
    capacity = sum(d.capacity for d in dormitories)
    occupied = sum(d.occupied for d in dormitories)
    return OccupancyReport(
        totals=Occupancy(capacity=capacity, occupied=occupied, free=capacity - occupied),
        dormitories=dormitories,
    )
