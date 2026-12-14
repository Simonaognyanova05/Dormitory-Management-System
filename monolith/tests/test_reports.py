"""Tests for the reports (FR-31, FR-32). No database: the data comes from fakes."""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.common.errors import ApiError
from app.db import get_db
from app.main import create_app
from app.modules.applications import repository as applications_repo
from app.modules.dormitories.schemas import DormitorySummary
from app.modules.dormitories.service import DormitoryService
from app.modules.identity.dependencies import CurrentUser, get_current_user
from app.modules.identity.models import Role, User
from app.modules.reports import service


def summary(name: str, capacity: int, occupied: int) -> DormitorySummary:
    return DormitorySummary(id=uuid.uuid4(), name=name, address=None, rooms=2,
                            capacity=capacity, occupied=occupied, free=capacity - occupied)


def test_every_status_is_counted_and_the_period_is_passed_on(monkeypatch):
    seen = []

    def count_by_status(db, created_from, created_to):
        seen.append((created_from, created_to))
        return {"submitted": 3, "approved": 2}

    monkeypatch.setattr(applications_repo, "count_by_status", count_by_status)

    report = service.applications_by_status(None, date(2026, 12, 1), date(2026, 12, 31))

    assert seen == [(date(2026, 12, 1), date(2026, 12, 31))]
    assert report.total == 5
    assert {s.status: s.count for s in report.statuses} == {
        "draft": 0, "submitted": 3, "under_review": 0, "needs_correction": 0, "approved": 2, "rejected": 0}


def test_period_must_not_end_before_it_starts():
    with pytest.raises(ApiError) as caught:
        service.applications_by_status(None, date(2026, 12, 31), date(2026, 12, 1))
    assert caught.value.code == "invalid_period"


def test_occupancy_adds_up_the_dormitories(monkeypatch):
    monkeypatch.setattr(DormitoryService, "list_dormitories",
                        lambda self: [summary("Block 1", 10, 4), summary("Block 2", 6, 6)])

    report = service.occupancy(None)

    assert report.totals.model_dump() == {"capacity": 16, "occupied": 10, "free": 6}
    assert [d.name for d in report.dormitories] == ["Block 1", "Block 2"]


@pytest.mark.parametrize("role,expected", [(Role.STUDENT, 403), (Role.ADMIN, 200)])
def test_reports_are_for_admins(monkeypatch, role, expected):
    monkeypatch.setattr(applications_repo, "count_by_status", lambda db, f, t: {})
    monkeypatch.setattr(DormitoryService, "list_dormitories", lambda self: [])
    app = create_app()
    user = User(id=uuid.uuid4(), email="u@example.com", full_name="U", role=role, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(user=user, session=None)
    app.dependency_overrides[get_db] = lambda: None
    client = TestClient(app)

    for path in ("/api/reports/applications-by-status", "/api/reports/occupancy"):
        assert client.get(path).status_code == expected
