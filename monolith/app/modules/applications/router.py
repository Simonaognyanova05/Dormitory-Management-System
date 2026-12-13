import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.common.pagination import Page, Pagination
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.schemas import (
    ApplicationDetail,
    ApplicationSummary,
    ApplicationUpdate,
    StatusChangeRequest,
)
from app.modules.applications.service import ApplicationService
from app.modules.identity.dependencies import AdminOnly, DbSession, LoggedIn

router = APIRouter(prefix="/applications", tags=["applications"])

ERRORS = {
    401: {"description": "Not logged in"},
    403: {"description": "Not allowed for this role, or wrong CSRF token"},
    404: {"description": "No such application, or it belongs to another student"},
}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ApplicationDetail,
    responses={**ERRORS, 409: {"description": "application_exists"}},
)
def create_application(current: LoggedIn, db: DbSession):
    """Start a new application as a draft (student)."""
    service = ApplicationService(db)
    return service.detail(service.create(current.user))


@router.get("", response_model=Page[ApplicationSummary], responses=ERRORS)
def list_applications(
    current: LoggedIn,
    db: DbSession,
    page: Pagination,
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    q: Annotated[
        str | None,
        Query(max_length=100, description="Admins only: part of the name, email or faculty number"),
    ] = None,
):
    """A student sees their own applications; an admin sees all, with filters."""
    items, total = ApplicationService(db).list_for(current.user, page, status_filter, q)
    return Page(items=items, page=page.page, page_size=page.page_size, total=total)


@router.get("/{application_id}", response_model=ApplicationDetail, responses=ERRORS)
def get_application(application_id: uuid.UUID, current: LoggedIn, db: DbSession):
    """One application with the student's data and the status history (owner or admin)."""
    service = ApplicationService(db)
    return service.detail(service.get_for(current.user, application_id))


@router.patch(
    "/{application_id}",
    response_model=ApplicationDetail,
    responses={**ERRORS, 409: {"description": "not_editable or faculty_number_taken"}},
)
def update_application(
    application_id: uuid.UUID, data: ApplicationUpdate, current: LoggedIn, db: DbSession
):
    """Change the data while the application is a draft or needs correction (student)."""
    service = ApplicationService(db)
    return service.detail(service.update(current.user, application_id, data))


@router.post(
    "/{application_id}/submit",
    response_model=ApplicationDetail,
    responses={
        **ERRORS,
        409: {"description": "invalid_transition"},
        422: {"description": "incomplete_application: details.missing lists what to add"},
    },
)
def submit_application(application_id: uuid.UUID, current: LoggedIn, db: DbSession):
    """Submit the application, or resubmit it after correction (student)."""
    service = ApplicationService(db)
    return service.detail(service.submit(current.user, application_id))


@router.post(
    "/{application_id}/status",
    response_model=ApplicationDetail,
    responses={
        **ERRORS,
        409: {"description": "invalid_transition"},
        422: {"description": "reason_required"},
    },
)
def change_status(
    application_id: uuid.UUID, data: StatusChangeRequest, current: AdminOnly, db: DbSession
):
    """Take for review, approve, reject or return for correction (admin)."""
    service = ApplicationService(db)
    application = service.review(current.user, application_id, data.target_status, data.reason)
    return service.detail(application)
