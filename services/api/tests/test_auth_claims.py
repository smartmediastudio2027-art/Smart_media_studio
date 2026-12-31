from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app import dependencies


SECRET = "test-secret-key-with-at-least-32-characters"


class FakeDB:
    def __init__(self, user=None):
        self.user = user
        self.lookups = []

    def get(self, model, subject):
        self.lookups.append(subject)
        return self.user


def credentials(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def signed_token(claims):
    return jwt.encode(claims, SECRET, algorithm="HS256")


@pytest.fixture(autouse=True)
def configured_secret(monkeypatch):
    monkeypatch.setattr(dependencies.settings, "jwt_secret_key", SECRET)


@pytest.mark.parametrize(
    "claims",
    [
        {"sub": "user-1", "iat": datetime.now(timezone.utc)},
        {"sub": "user-1", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        {"sub": "user-1", "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        {"sub": " ", "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
    ],
)
def test_auth_rejects_tokens_with_missing_or_invalid_required_claims(claims):
    db = FakeDB(user=SimpleNamespace(is_active=True))
    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(credentials(signed_token(claims)), db)
    assert error.value.status_code == 401
    assert db.lookups == []


def test_auth_accepts_complete_valid_token_for_active_user():
    user = SimpleNamespace(is_active=True)
    db = FakeDB(user=user)
    token = signed_token({
        "sub": "user-1",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    })

    assert dependencies.get_current_user(credentials(token), db) is user
    assert db.lookups == ["user-1"]


def test_auth_rejects_expired_token_before_database_lookup():
    db = FakeDB(user=SimpleNamespace(is_active=True))
    token = signed_token({
        "sub": "user-1",
        "iat": datetime.now(timezone.utc) - timedelta(minutes=10),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
    })

    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(credentials(token), db)
    assert error.value.status_code == 401
    assert db.lookups == []
