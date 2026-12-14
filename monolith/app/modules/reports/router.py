from datetime import date

from fastapi import APIRouter

from app.modules.identity.dependencies import AdminOnly, DbSession
from app.modules.reports import service
from app.modules.reports.schemas import ApplicationsByStatus, OccupancyReport

router = APIRouter(prefix="/reports", tags=["reports"])

ERRORS = {401: {"description": "Not logged in"}, 403: {"description": "Admins only"}}


@router.get(
    "/applications-by-status",
    response_model=ApplicationsByStatus,
    responses={**ERRORS, 422: {"description": "invalid_period"}},
)
def applications_by_status(
    current: AdminOnly, db: DbSession, created_from: date | None = None, created_to: date | None = None
):
    """How many applications are in each status, optionally only those created in a period (FR-31)."""
    return service.applications_by_status(db, created_from, created_to)


@router.get("/occupancy", response_model=OccupancyReport, responses=ERRORS)
def occupancy(current: AdminOnly, db: DbSession):
    """Free and occupied places per dormitory and in total (FR-32)."""
    return service.occupancy(db)
