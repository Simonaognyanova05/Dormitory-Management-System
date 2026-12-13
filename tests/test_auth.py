"""Tests for registration, login, logout, /me and the access guards (Issue #5).

They do not need a database: the identity repository is replaced by a small
in-memory version, so the tests check our logic and never touch Supabase.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import create_app
from app.modules.identity import rate_limit, repository
from app.modules.identity.dependencies import AdminOnly, MedicalAccess
from app.modules.identity.models import Role, User, UserSession

PASSWORD = "parola123"


class FakeDb:
    """Stands in for the database session; the repository below keeps the data."""

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.sessions: dict[uuid.UUID, UserSession] = {}

    def get_user_by_email(self, db, email):
        return next((u for u in self.users.values() if u.email.lower() == email.lower()), None)

    def get_user_by_id(self, db, user_id):
        return self.users.get(user_id)

    def create_student(self, db, email, password_hash, full_name):
        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            role=Role.STUDENT,
            can_view_medical=False,
            is_active=True,
        )
        self.users[user.id] = user
        return user

    def create_admin(self, db, email, password_hash, full_name, can_view_medical):
        user = self.create_student(db, email, password_hash, full_name)
        user.role = Role.ADMIN
        user.can_view_medical = can_view_medical
        return user

    def create_session(self, db, user_id, token_hash, csrf_token, expires_at):
        session = UserSession(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash=token_hash,
            csrf_token=csrf_token,
            expires_at=expires_at,
        )
        self.sessions[session.id] = session
        return session

    def get_session_by_token_hash(self, db, token_hash):
        return next((s for s in self.sessions.values() if s.token_hash == token_hash), None)

    def delete_session(self, db, session_id):
        self.sessions.pop(session_id, None)

    def delete_expired_sessions(self, db, user_id, now):
        for session in list(self.sessions.values()):
            if session.user_id == user_id and session.expires_at <= now:
                del self.sessions[session.id]


@pytest.fixture
def store(monkeypatch) -> InMemoryRepository:
    fake = InMemoryRepository()
    for name in (
        "get_user_by_email",
        "get_user_by_id",
        "create_student",
        "create_admin",
        "create_session",
        "get_session_by_token_hash",
        "delete_session",
        "delete_expired_sessions",
    ):
        monkeypatch.setattr(repository, name, getattr(fake, name))
    return fake


@pytest.fixture(autouse=True)
def clean_rate_limits():
    for limiter in (rate_limit.by_email, rate_limit.by_ip, rate_limit.registrations_by_ip):
        limiter.clear()
    yield


@pytest.fixture
def app(store):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: FakeDb()

    # Test-only addresses to try the guards that other modules will use.
    @app.get("/api/_test/admin")
    def admin_page(current: AdminOnly):
        return {"email": current.user.email}

    @app.get("/api/_test/medical")
    def medical_page(current: MedicalAccess):
        return {"email": current.user.email}

    return app


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


def register(client, email="student@example.com", password=PASSWORD, full_name="Test Student"):
    return client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )


def login(client, email="student@example.com", password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def error_code(response) -> str:
    return response.json()["error"]["code"]


# Registration


def test_register_creates_student(client, store):
    response = register(client, email="Ivan@Example.com", full_name="  Ivan Ivanov ")

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ivan@example.com"
    assert body["full_name"] == "Ivan Ivanov"
    assert body["role"] == "student"
    assert "password" not in response.text


def test_password_is_stored_as_argon2_hash(client, store):
    register(client)

    user = next(iter(store.users.values()))
    assert user.password_hash.startswith("$argon2id$")
    assert PASSWORD not in user.password_hash


def test_register_cannot_choose_admin_role(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "a@example.com", "password": PASSWORD, "full_name": "A", "role": "admin"},
    )

    assert response.status_code == 201
    assert response.json()["role"] == "student"


def test_register_same_email_twice_is_rejected(client):
    register(client, email="ivan@example.com")
    response = register(client, email="IVAN@example.com")

    assert response.status_code == 409
    assert error_code(response) == "email_taken"


def test_register_same_email_at_the_same_moment_is_409(client, monkeypatch):
    # The other request committed first: the unique index fires at this request's flush.
    def create_student(db, email, password_hash, full_name):
        raise IntegrityError("INSERT", {}, Exception("uq_users_email_lower"))

    monkeypatch.setattr(repository, "create_student", create_student)
    response = register(client)

    assert response.status_code == 409
    assert error_code(response) == "email_taken"


def test_register_validates_input(client):
    response = register(client, email="not-an-email", password="123", full_name="   ")

    assert response.status_code == 422
    fields = {f["field"] for f in response.json()["error"]["details"]["fields"]}
    assert fields == {"email", "password", "full_name"}


def test_too_many_registrations_from_one_computer(client):
    for i in range(10):
        assert register(client, email=f"user{i}@example.com").status_code == 201

    response = register(client, email="one-more@example.com")
    assert response.status_code == 429
    assert error_code(response) == "too_many_attempts"


# Login and /me


def test_login_sets_safe_cookie_and_me_works(client):
    register(client)
    response = login(client)

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "student@example.com"
    assert response.json()["csrf_token"]
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "student"


def test_wrong_password_and_unknown_email_get_same_answer(client):
    register(client)
    wrong_password = login(client, password="wrong-password")
    unknown_email = login(client, email="nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert error_code(wrong_password) == "invalid_credentials"


def test_me_without_login_is_401(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    assert error_code(response) == "unauthorized"


def test_expired_session_is_401(client, store):
    register(client)
    login(client)
    for session in store.sessions.values():
        session.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    assert client.get("/api/auth/me").status_code == 401


def test_inactive_user_cannot_log_in(client, store):
    register(client)
    next(iter(store.users.values())).is_active = False

    assert login(client).status_code == 401


# Logout and CSRF


def test_logout_needs_csrf_token(client):
    register(client)
    csrf = login(client).json()["csrf_token"]

    no_token = client.post("/api/auth/logout")
    wrong_token = client.post("/api/auth/logout", headers={"X-CSRFToken": "wrong"})
    assert no_token.status_code == wrong_token.status_code == 403
    assert error_code(no_token) == "csrf_failed"

    ok = client.post("/api/auth/logout", headers={"X-CSRFToken": csrf})
    assert ok.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_non_ascii_csrf_token_is_403_not_500(client):
    register(client)
    login(client)

    response = client.post("/api/auth/logout", headers={"X-CSRFToken": "é".encode("latin-1")})
    assert response.status_code == 403
    assert error_code(response) == "csrf_failed"


def test_login_removes_expired_sessions(client, store):
    register(client)
    login(client)
    old = next(iter(store.sessions.values()))
    old.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    login(client)
    assert old.id not in store.sessions
    assert len(store.sessions) == 1


# Roles


def make_admin(store, email, can_view_medical=False):
    user = next(u for u in store.users.values() if u.email == email)
    user.role = Role.ADMIN
    user.can_view_medical = can_view_medical


def test_admin_page_rules(app, store):
    nobody = TestClient(app)
    assert nobody.get("/api/_test/admin").status_code == 401

    student = TestClient(app)
    register(student)
    login(student)
    response = student.get("/api/_test/admin")
    assert response.status_code == 403
    assert error_code(response) == "forbidden"

    admin = TestClient(app)
    register(admin, email="admin@example.com")
    make_admin(store, "admin@example.com")
    login(admin, email="admin@example.com")
    assert admin.get("/api/_test/admin").status_code == 200


def test_medical_documents_need_extra_permission(app, store):
    register(TestClient(app), email="admin@example.com")
    register(TestClient(app), email="doctor@example.com")
    make_admin(store, "admin@example.com", can_view_medical=False)
    make_admin(store, "doctor@example.com", can_view_medical=True)

    admin = TestClient(app)
    login(admin, email="admin@example.com")
    doctor = TestClient(app)
    login(doctor, email="doctor@example.com")

    assert admin.get("/api/_test/medical").status_code == 403
    assert doctor.get("/api/_test/medical").status_code == 200


# Too many attempts


def test_email_is_locked_after_five_wrong_passwords(client):
    register(client)
    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401

    response = login(client)  # even the right password is refused now
    assert response.status_code == 429
    assert error_code(response) == "too_many_attempts"
    assert response.json()["error"]["details"]["retry_after_seconds"] > 0


def test_one_computer_is_locked_after_twenty_failures(client):
    for i in range(20):
        assert login(client, email=f"user{i}@example.com").status_code == 401

    assert login(client, email="another@example.com").status_code == 429


def test_login_errors_that_are_not_wrong_passwords_are_not_counted(app, store, monkeypatch):
    register(TestClient(app))

    def broken(db, email):
        raise RuntimeError("database is down")

    real = store.get_user_by_email
    monkeypatch.setattr(repository, "get_user_by_email", broken)
    failing = TestClient(app, raise_server_exceptions=False)
    for _ in range(6):
        assert login(failing).status_code == 500

    monkeypatch.setattr(repository, "get_user_by_email", real)
    assert login(TestClient(app)).status_code == 200


def test_successful_login_resets_email_counter(client):
    register(client)
    for _ in range(4):
        login(client, password="wrong-password")
    assert login(client).status_code == 200

    for _ in range(4):
        login(client, password="wrong-password")
    assert login(client).status_code == 200


def test_successful_logins_do_not_use_up_the_computer_limit(client):
    register(client)
    for _ in range(21):  # one more than the limit of 20
        assert login(client).status_code == 200


def test_parallel_wrong_passwords_are_limited(client, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from app.modules.identity import service

    register(client)
    # Make every password check wait until all requests have arrived.
    gate = threading.Barrier(10, timeout=0.5)
    real_verify = service.verify_password

    def slow_verify(password_hash, password):
        try:
            gate.wait()
        except threading.BrokenBarrierError:
            pass
        return real_verify(password_hash, password)

    monkeypatch.setattr(service, "verify_password", slow_verify)
    with ThreadPoolExecutor(10) as pool:
        codes = list(pool.map(lambda _: login(client, password="wrong").status_code, range(10)))

    assert codes.count(401) == 5
    assert codes.count(429) == 5


def test_limiter_forgets_old_keys(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    limiter = rate_limit.AttemptLimiter(max_attempts=5, window_seconds=60, message="x")

    for i in range(100):
        limiter.record(f"random{i}@example.com")
    assert len(limiter._attempts) == 100

    clock[0] += 61
    limiter.record("new@example.com")  # triggers the sweep
    assert list(limiter._attempts) == ["new@example.com"]


# Admin accounts from the command line


@pytest.fixture
def cli(store, monkeypatch):
    from contextlib import nullcontext

    from app.modules.identity import cli

    monkeypatch.setattr(cli, "SessionLocal", lambda: nullcontext(FakeDb()))
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": PASSWORD)
    return cli


def test_cli_create_admin_can_log_in(cli, client, store):
    assert cli.main(["create-admin", "Boss@Example.com", "The Boss", "--medical"]) == 0

    user = next(iter(store.users.values()))
    assert (user.email, user.role, user.can_view_medical) == ("boss@example.com", "admin", True)
    assert user.password_hash.startswith("$argon2id$")
    assert login(client, email="boss@example.com").json()["user"]["role"] == "admin"


def test_cli_make_admin_promotes_existing_student(cli, client, store):
    register(client)

    assert cli.main(["make-admin", "student@example.com"]) == 0
    user = next(iter(store.users.values()))
    assert (user.role, user.can_view_medical) == ("admin", False)


def test_cli_reports_errors(cli, client, capsys):
    assert cli.main(["make-admin", "nobody@example.com"]) == 1
    register(client)
    assert cli.main(["create-admin", "student@example.com", "X"]) == 1
    assert cli.main(["create-admin", "not-an-email", "X"]) == 1

    errors = capsys.readouterr().err
    assert "No user with this email." in errors
    assert "already registered" in errors
    assert "email" in errors
