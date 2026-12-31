import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.routers import auth as auth_routes

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(auth_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(settings, "jwt_secret_key", "test-secret-key-with-at-least-32-characters")
    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_health_endpoint_returns_ok(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_projects_require_authentication(client):
    response = client.get("/api/v1/projects")
    assert response.status_code == 401


def register_and_login(client, email):
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "correct-horse-battery-staple"},
    )
    assert logged_in.status_code == 200
    return logged_in.json()["access_token"]


def test_user_can_create_and_list_own_projects(client):
    token = register_and_login(client, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "پروژه آزمایشی", "description": "شرح آزمایشی"},
    )
    assert created.status_code == 201
    listed = client.get("/api/v1/projects", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["name"] == "پروژه آزمایشی"


def test_project_is_not_visible_to_another_user(client):
    owner_token = register_and_login(client, "owner2@example.com")
    other_token = register_and_login(client, "other@example.com")
    created = client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "خصوصی"},
    )
    project_id = created.json()["id"]
    response = client.get(
        f"/api/v1/projects/{project_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 404
