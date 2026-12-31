import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.routers import auth as auth_routes, generation as generation_routes, media as media_routes, quality as quality_routes


engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(auth_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(generation_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(media_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(quality_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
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
