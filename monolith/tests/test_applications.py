"""Tests for the applications module: drafts, editing, submission and the status machine.

They do not need a database: the applications and identity repositories are
replaced by small in-memory versions, and the logged-in user is chosen per
request with the X-Test-User header.
"""

import itertools
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.common import events
from app.common.errors import ApiError
from app.db import get_db
from app.main import create_app
from app.modules.applications import repository as app_repo
from app.modules.applications.events import ApplicationStatusChanged
from app.modules.applications.models import Application, ApplicationStatus, ApplicationStatusHistory
from app.modules.applications.service import TRANSITIONS, ApplicationService
from app.modules.documents import service as documents_service
from app.modules.identity import repository as identity_repo
from app.modules.identity.dependencies import CurrentUser, NotAuthenticated, get_current_user
from app.modules.identity.models import Role, StudentProfile, User
from app.modules.notifications import repository as notifications_repo
from app.modules.notifications.models import Notification

S = ApplicationStatus
ALL_STATUSES = list(ApplicationStatus)

COMPLETE_PROFILE = {
    "faculty_number": "121222001",
    "specialty": "Computer Systems and Technologies",
    "course": 3,
    "permanent_address": "Plovdiv, 1 Main St",
}


class FakeDb:
    """Stands in for the database session; the fakes below keep the data."""

    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


class Store:
    """In-memory replacement for the repository functions the module uses."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.profiles: dict[uuid.UUID, StudentProfile] = {}
        self.applications: dict[uuid.UUID, Application] = {}
        self.history: list[ApplicationStatusHistory] = []
        self.confirmed_docs: dict[uuid.UUID, set[str]] = {}
        self.notifications: list[Notification] = []
        self._clock = datetime(2026, 12, 1, tzinfo=UTC)

    def now(self) -> datetime:
        self._clock += timedelta(seconds=1)
        return self._clock

    # Test helpers

    def add_user(self, name: str, role: Role = Role.STUDENT, profile: dict | None = None) -> User:
        user = User(
            id=uuid.uuid4(),
            email=f"{name.lower()}@example.com",
            full_name=name,
            role=role,
            is_active=True,
            can_view_medical=False,
        )
        self.users[user.id] = user
        if role == Role.STUDENT:
            self.profiles[user.id] = StudentProfile(user_id=user.id, **(profile or {}))
        return user

    def add_application(self, student: User, status: S = S.DRAFT) -> Application:
        application = self.create_application(None, student.id)
        application.status = status
        return application

    # identity.repository

    def get_user_by_id(self, db, user_id):
        return self.users.get(user_id)

    def get_users_by_ids(self, db, user_ids):
        return [self.users[i] for i in user_ids if i in self.users]

    def get_student_profile(self, db, user_id):
        return self.profiles.get(user_id)

    def add_student_profile(self, db, profile):
        self.profiles[profile.user_id] = profile

    def search_student_ids(self, db, text):
        text = text.lower()
        return [
            u.id
            for u in self.users.values()
            if u.role == Role.STUDENT
            and (
                text in u.full_name.lower()
                or text in u.email.lower()
                or text in (self.profiles[u.id].faculty_number or "").lower()
            )
        ]

    # applications.repository

    def create_application(self, db, student_id):
        now = self.now()
        application = Application(
            id=uuid.uuid4(),
            student_id=student_id,
            status=S.DRAFT,
            created_at=now,
            updated_at=now,
        )
        self.applications[application.id] = application
        return application

    def get_application(self, db, application_id, for_update=False):
        return self.applications.get(application_id)

    def get_open_application(self, db, student_id):
        return next(
            (
                a
                for a in self.applications.values()
                if a.student_id == student_id and a.status != S.REJECTED
            ),
            None,
        )

    def list_applications(self, db, *, offset, limit, student_ids=None, status=None):
        found = [
            a
            for a in self.applications.values()
            if (student_ids is None or a.student_id in student_ids)
            and (status is None or a.status == status)
        ]
        found.sort(key=lambda a: a.created_at, reverse=True)
        return found[offset : offset + limit], len(found)

    def set_status(self, db, application, status, **fields):
        application.status = status
        for name, value in fields.items():
            setattr(application, name, value)
        application.updated_at = self.now()

    def touch(self, db, application):
        application.updated_at = self.now()

    def add_history(self, db, application_id, from_status, to_status, changed_by, reason):
        row = ApplicationStatusHistory(
            id=uuid.uuid4(),
            application_id=application_id,
            from_status=from_status,
            to_status=to_status,
            changed_by=changed_by,
            reason=reason,
            changed_at=self.now(),
        )
        self.history.append(row)
        return row

    def list_history(self, db, application_id):
        return [h for h in self.history if h.application_id == application_id]

    # notifications.repository

    def add_notification(self, db, notification):
        notification.id = uuid.uuid4()
        notification.created_at = self.now()
        self.notifications.append(notification)

    def list_notifications(self, db, recipient_id, *, offset, limit):
        mine = [n for n in reversed(self.notifications) if n.recipient_id == recipient_id]
        unread = sum(n.read_at is None for n in mine)
        return mine[offset : offset + limit], len(mine), unread

    def mark_all_read(self, db, recipient_id):
        for n in self.notifications:
            if n.recipient_id == recipient_id and n.read_at is None:
                n.read_at = self.now()

    # documents.service

    def confirmed_document_types(self, db, application_id):
        return self.confirmed_docs.get(application_id, set())


@pytest.fixture
def store(monkeypatch) -> Store:
    fake = Store()
    for name in (
        "get_user_by_id",
        "get_users_by_ids",
        "get_student_profile",
        "add_student_profile",
        "search_student_ids",
    ):
        monkeypatch.setattr(identity_repo, name, getattr(fake, name))
    for name in (
        "create_application",
        "get_application",
        "get_open_application",
        "list_applications",
        "set_status",
        "touch",
        "add_history",
        "list_history",
    ):
        monkeypatch.setattr(app_repo, name, getattr(fake, name))
    monkeypatch.setattr(documents_service, "confirmed_document_types", fake.confirmed_document_types)
    monkeypatch.setattr(notifications_repo, "add", fake.add_notification)
    monkeypatch.setattr(notifications_repo, "list_for", fake.list_notifications)
    monkeypatch.setattr(notifications_repo, "mark_all_read", fake.mark_all_read)
    return fake


@pytest.fixture
def db() -> FakeDb:
    return FakeDb()


@pytest.fixture
def published(monkeypatch):
    """Every ApplicationStatusChanged event published during the test."""
    seen: list[ApplicationStatusChanged] = []

    def handler(db, event):
        seen.append(event)

    events.subscribe(ApplicationStatusChanged, handler)
    yield seen
    events.unsubscribe(ApplicationStatusChanged, handler)


@pytest.fixture
def client(store, db) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db

    def current_user(request: Request) -> CurrentUser:
        user_id = request.headers.get("X-Test-User")
        if not user_id or uuid.UUID(user_id) not in store.users:
            raise NotAuthenticated()
        return CurrentUser(user=store.users[uuid.UUID(user_id)], session=None)

    app.dependency_overrides[get_current_user] = current_user
    return TestClient(app)


def as_(user: User) -> dict[str, str]:
    return {"X-Test-User": str(user.id)}


def error(response) -> dict:
    return response.json()["error"]


@pytest.fixture
def student(store) -> User:
    return store.add_user("Ivan", profile=COMPLETE_PROFILE)


@pytest.fixture
def admin(store) -> User:
    return store.add_user("Admin", role=Role.ADMIN)


def ready_to_submit(store: Store, application: Application) -> None:
    store.confirmed_docs[application.id] = {"student_status_certificate"}


# Creating a draft


def test_student_creates_draft(client, store, student):
    response = client.post("/api/applications", headers=as_(student))

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["student_id"] == str(student.id)
    assert body["editable"] is True
    assert body["applicant"]["faculty_number"] == "121222001"
    assert [(h["from_status"], h["to_status"]) for h in body["history"]] == [(None, "draft")]


def test_second_open_application_is_409(client, student):
    client.post("/api/applications", headers=as_(student))
    response = client.post("/api/applications", headers=as_(student))

    assert response.status_code == 409
    assert error(response)["code"] == "application_exists"


def test_each_role_only_uses_its_own_endpoints(client, store, student, admin):
    draft = store.add_application(student)
    ready_to_submit(store, draft)
    submitted = store.add_application(store.add_user("Maria", profile=COMPLETE_PROFILE), S.SUBMITTED)

    assert client.post("/api/applications", headers=as_(admin)).status_code == 403
    assert client.patch(f"/api/applications/{draft.id}", json={"course": 1},
                        headers=as_(admin)).status_code == 403
    assert client.post(f"/api/applications/{draft.id}/submit", headers=as_(admin)).status_code == 403
    assert client.post(f"/api/applications/{submitted.id}/status",
                       json={"target_status": "under_review"}, headers=as_(student)).status_code == 403
    assert (draft.status, submitted.status) == (S.DRAFT, S.SUBMITTED)


# Reading


def test_other_students_application_is_404_not_403(client, store, student):
    other = store.add_user("Maria")
    application = store.add_application(other)

    response = client.get(f"/api/applications/{application.id}", headers=as_(student))
    missing = client.get(f"/api/applications/{uuid.uuid4()}", headers=as_(student))

    assert response.status_code == missing.status_code == 404
    assert response.json() == missing.json()


def test_other_student_cannot_edit_or_submit_either(client, store, student):
    other = store.add_user("Maria", profile=COMPLETE_PROFILE)
    application = store.add_application(other)
    ready_to_submit(store, application)
    url = f"/api/applications/{application.id}"

    assert client.patch(url, json={"specialty": "X"}, headers=as_(student)).status_code == 404
    assert client.post(f"{url}/submit", headers=as_(student)).status_code == 404
    assert application.status == S.DRAFT


def test_student_lists_only_own(client, store, student):
    mine = store.add_application(student)
    store.add_application(store.add_user("Maria"))

    body = client.get("/api/applications", headers=as_(student)).json()

    assert body["total"] == 1
    assert [item["id"] for item in body["items"]] == [str(mine.id)]


def test_admin_lists_all_with_filters_and_pages(client, store, admin):
    students = [store.add_user(f"Student{i}", profile={"faculty_number": f"FN{i}"}) for i in range(5)]
    for i, s in enumerate(students):
        store.add_application(s, S.SUBMITTED if i % 2 == 0 else S.DRAFT)

    everything = client.get("/api/applications", headers=as_(admin)).json()
    submitted = client.get("/api/applications?status=submitted", headers=as_(admin)).json()
    by_name = client.get("/api/applications?q=student3", headers=as_(admin)).json()
    by_number = client.get("/api/applications?q=fn4", headers=as_(admin)).json()
    page2 = client.get("/api/applications?page=2&page_size=2", headers=as_(admin)).json()

    assert everything["total"] == 5
    assert submitted["total"] == 3
    assert {i["status"] for i in submitted["items"]} == {"submitted"}
    assert [i["student"]["full_name"] for i in by_name["items"]] == ["Student3"]
    assert [i["student"]["full_name"] for i in by_number["items"]] == ["Student4"]
    assert (page2["page"], page2["page_size"], page2["total"], len(page2["items"])) == (2, 2, 5, 2)


# Editing


@pytest.mark.parametrize("status", [S.DRAFT, S.NEEDS_CORRECTION])
def test_student_edits_in_draft_and_needs_correction(client, store, student, status):
    application = store.add_application(student, status)

    response = client.patch(
        f"/api/applications/{application.id}",
        json={"specialty": "  Informatics ", "course": 4, "phone": "0888123456"},
        headers=as_(student),
    )

    assert response.status_code == 200
    applicant = response.json()["applicant"]
    assert (applicant["specialty"], applicant["course"], applicant["phone"]) == (
        "Informatics",
        4,
        "0888123456",
    )
    assert applicant["faculty_number"] == "121222001"  # not sent, so not changed


@pytest.mark.parametrize("status", [S.SUBMITTED, S.APPROVED])
def test_edit_in_other_statuses_is_409(client, store, student, status):
    application = store.add_application(student, status)

    response = client.patch(
        f"/api/applications/{application.id}", json={"course": 2}, headers=as_(student)
    )

    assert response.status_code == 409
    assert error(response)["code"] == "not_editable"
    assert store.profiles[student.id].course == 3


def test_edit_validates_input(client, store, student):
    application = store.add_application(student)

    response = client.patch(
        f"/api/applications/{application.id}",
        json={"course": 9, "full_name": "  ", "role": "admin"},
        headers=as_(student),
    )

    assert response.status_code == 422
    fields = {f["field"]: (f["code"], f["params"]) for f in error(response)["details"]["fields"]}
    assert fields == {
        "course": ("less_than_equal", {"le": 6}),
        "full_name": ("required", {}),
        "role": ("extra_forbidden", {}),
    }


# Submitting


def test_submit_lists_everything_missing(client, store):
    student = store.add_user("Petar", profile={"faculty_number": "121222002"})
    application = store.add_application(student)

    response = client.post(f"/api/applications/{application.id}/submit", headers=as_(student))

    assert response.status_code == 422
    assert error(response)["code"] == "incomplete_application"
    missing = {(m["kind"], m["name"]) for m in error(response)["details"]["missing"]}
    assert missing == {
        ("field", "specialty"),
        ("field", "course"),
        ("field", "permanent_address"),
        ("document", "student_status_certificate"),
    }
    assert application.status == S.DRAFT
    assert store.list_history(None, application.id) == []


# Admin status changes over HTTP


def admin_change(client, admin, application, target, reason="Because"):
    body = {"target_status": target}
    if reason is not None:
        body["reason"] = reason
    return client.post(
        f"/api/applications/{application.id}/status", json=body, headers=as_(admin)
    )


def test_admin_cannot_skip_the_review(client, store, student, admin):
    application = store.add_application(student, S.SUBMITTED)

    response = admin_change(client, admin, application, "approved")

    assert response.status_code == 409
    assert error(response)["code"] == "invalid_transition"
    assert application.status == S.SUBMITTED


def test_full_happy_path_and_history(client, store, student, admin, published):
    created = client.post("/api/applications", headers=as_(student)).json()
    application = store.applications[uuid.UUID(created["id"])]
    ready_to_submit(store, application)
    url = f"/api/applications/{application.id}"

    client.post(f"{url}/submit", headers=as_(student))
    admin_change(client, admin, application, "under_review", reason=None)
    response = admin_change(client, admin, application, "approved", reason=None)

    assert response.status_code == 200
    assert response.json()["submitted_at"] is not None
    assert response.json()["editable"] is False
    history = response.json()["history"]
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        (None, "draft"),
        ("draft", "submitted"),
        ("submitted", "under_review"),
        ("under_review", "approved"),
    ]
    assert [h["changed_by"] for h in history[2:]] == [str(admin.id)] * 2
    assert [(e.from_status, e.to_status, e.actor_id) for e in published] == [
        ("draft", "submitted", student.id),
        ("submitted", "under_review", admin.id),
        ("under_review", "approved", admin.id),
    ]
    assert {(e.application_id, e.student_id) for e in published} == {(application.id, student.id)}

    # The student sees the new status (AC-06).
    mine = client.get("/api/applications", headers=as_(student)).json()["items"]
    assert mine[0]["status"] == "approved"


@pytest.mark.parametrize("target,reason", [("needs_correction", None), ("rejected", "   ")])
def test_reason_required(client, store, student, admin, target, reason):
    application = store.add_application(student, S.UNDER_REVIEW)

    response = admin_change(client, admin, application, target, reason=reason)

    assert response.status_code == 422
    assert error(response)["code"] == "reason_required"
    assert application.status == S.UNDER_REVIEW
    assert store.history == []


def test_reject_saves_reason(client, store, student, admin, published):
    application = store.add_application(student, S.UNDER_REVIEW)

    response = admin_change(client, admin, application, "rejected", reason="  No free places ")

    assert response.json()["decision_reason"] == "No free places"
    assert response.json()["history"][-1]["reason"] == "No free places"
    assert published[0].reason == "No free places"


# Notifications (FR-11, FR-33)


def test_student_is_notified_of_admin_changes_only(client, store, student, admin):
    application = store.add_application(student, S.DRAFT)
    ready_to_submit(store, application)
    client.post(f"/api/applications/{application.id}/submit", headers=as_(student))
    admin_change(client, admin, application, "under_review", reason=None)
    admin_change(client, admin, application, "rejected", reason="No free places")

    response = client.get("/api/notifications", headers=as_(student))

    body = response.json()
    assert [n["message"] for n in body["items"]] == [
        "Your application was rejected. Reason: No free places",
        "Your application is under review.",
    ]
    assert [(n["status"], n["reason"]) for n in body["items"]] == [
        ("rejected", "No free places"),
        ("under_review", None),
    ]
    assert {n["application_id"] for n in body["items"]} == {str(application.id)}
    assert (body["total"], body["unread"]) == (2, 2)
    assert client.get("/api/notifications", headers=as_(admin)).json()["total"] == 0


def test_mark_all_read(client, store, student, admin):
    other = store.add_user("Maria", profile=COMPLETE_PROFILE)
    for owner in (student, other):
        admin_change(client, admin, store.add_application(owner, S.SUBMITTED), "under_review", None)

    response = client.post("/api/notifications/read", headers=as_(student))

    assert response.status_code == 204
    assert client.get("/api/notifications", headers=as_(student)).json()["unread"] == 0
    assert client.get("/api/notifications", headers=as_(other)).json()["unread"] == 1


# change_status directly


def make_actor(store, student, role):
    return student if role == Role.STUDENT else store.add_user("Admin", role=Role.ADMIN)


@pytest.mark.parametrize("current,target", list(TRANSITIONS))
def test_every_allowed_transition(store, db, published, current, target):
    student = store.add_user("Ivan", profile=COMPLETE_PROFILE)
    actor = make_actor(store, student, TRANSITIONS[(current, target)].role)
    application = store.add_application(student, current)
    ready_to_submit(store, application)

    ApplicationService(db).change_status(application, target, actor, reason="Because")

    assert application.status == target
    assert [(h.from_status, h.to_status, h.changed_by) for h in store.history] == [
        (current, target, actor.id)
    ]
    assert len(published) == 1
    assert db.commits == 1


def test_every_other_transition_is_refused(store, db, published):
    student = store.add_user("Ivan", profile=COMPLETE_PROFILE)
    refused = 0
    for role in (Role.STUDENT, Role.ADMIN):
        actor = make_actor(store, student, role)
        for current, target in itertools.product(ALL_STATUSES, ALL_STATUSES):
            rule = TRANSITIONS.get((current, target))
            if rule is not None and rule.role == role:
                continue
            application = store.add_application(student, current)
            ready_to_submit(store, application)

            with pytest.raises(ApiError) as caught:
                ApplicationService(db).change_status(application, target, actor, reason="Because")

            assert (caught.value.status_code, caught.value.code) == (409, "invalid_transition"), (
                role, current, target)
            assert application.status == current
            refused += 1

    assert refused == 2 * len(ALL_STATUSES) ** 2 - len(TRANSITIONS)
    assert store.history == [] and published == [] and db.commits == 0


def test_change_status_rolls_back_when_a_subscriber_fails(store, db, admin):
    student = store.add_user("Ivan", profile=COMPLETE_PROFILE)
    application = store.add_application(student, S.SUBMITTED)

    def broken(db, event):
        raise RuntimeError("notification failed")

    events.subscribe(ApplicationStatusChanged, broken)
    try:
        with pytest.raises(RuntimeError):
            ApplicationService(db).change_status(application, S.UNDER_REVIEW, admin)
    finally:
        events.unsubscribe(ApplicationStatusChanged, broken)

    assert db.commits == 0
    assert db.rollbacks == 1


# The data as submitted


def test_decided_application_keeps_the_data_it_was_submitted_with(client, store, student, admin):
    old = store.add_application(student)
    ready_to_submit(store, old)
    url = f"/api/applications/{old.id}"
    client.post(f"{url}/submit", headers=as_(student))
    admin_change(client, admin, old, "under_review", reason=None)
    admin_change(client, admin, old, "rejected", reason="No places")

    new = client.post("/api/applications", headers=as_(student)).json()
    client.patch(f"/api/applications/{new['id']}", json={"course": 4, "full_name": "Ivan Petrov"},
                 headers=as_(student))

    old_view = client.get(url, headers=as_(admin)).json()["applicant"]
    new_view = client.get(f"/api/applications/{new['id']}", headers=as_(student)).json()["applicant"]
    listed = {i["id"]: i["student"]["full_name"]
              for i in client.get("/api/applications", headers=as_(admin)).json()["items"]}
    assert (old_view["course"], old_view["full_name"]) == (3, "Ivan")
    assert (new_view["course"], new_view["full_name"]) == (4, "Ivan Petrov")
    assert listed == {str(old.id): "Ivan", new["id"]: "Ivan Petrov"}


def test_returned_application_shows_the_data_being_corrected(client, store, student, admin):
    application = store.add_application(student)
    ready_to_submit(store, application)
    url = f"/api/applications/{application.id}"
    client.post(f"{url}/submit", headers=as_(student))
    admin_change(client, admin, application, "under_review", reason=None)
    admin_change(client, admin, application, "needs_correction", reason="Wrong course")

    client.patch(url, json={"course": 5}, headers=as_(student))
    assert client.get(url, headers=as_(admin)).json()["applicant"]["course"] == 5

    response = client.post(f"{url}/submit", headers=as_(student))
    assert response.json()["status"] == "submitted"
    assert response.json()["admin_note"] == "Wrong course"
    assert application.applicant_snapshot["course"] == 5
