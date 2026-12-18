import os

# Must run BEFORE importing the app: settings and the engine read these at import time.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://blog:blog@localhost:5434/blog_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("SECRET_KEY", "test-secret-key-only-for-tests-0123456789")

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.cache import get_redis
from app.database import get_db
from app.main import app
from app.models import Base, User
from app.tasks import send_verification_email, send_welcome_email

engine = create_engine(TEST_DATABASE_URL)


@pytest.fixture(scope="session", autouse=True)
def create_schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db, fake_redis):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(db, client):
    def _make(email: str, password: str = "12345678", role: str = "user") -> dict:
        response = client.post(
            "/v1/auth/register",
            json={"name": "Test", "email": email, "password": password},
        )
        assert response.status_code == 201
        user_id = response.json()["id"]
        if role != "user":
            db.get(User, user_id).role = role
            db.flush()
        response = client.post(
            "/v1/auth/login", data={"username": email, "password": password}
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
        return {"id": user_id, "headers": {"Authorization": f"Bearer {token}"}}

    return _make


@pytest.fixture
def fake_redis():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture(autouse=True)
def queued_emails(monkeypatch):
    """Record .delay() calls as (task_name, *args) instead of using a real queue."""
    calls = []
    for name, task in (
        ("send_welcome_email", send_welcome_email),
        ("send_verification_email", send_verification_email),
    ):
        monkeypatch.setattr(
            task, "delay", lambda *args, name=name: calls.append((name, *args))
        )
    return calls
