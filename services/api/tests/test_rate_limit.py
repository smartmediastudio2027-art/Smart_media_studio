import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import rate_limit


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}

    def incr(self, key):
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    def expire(self, key, seconds):
        self.expirations[key] = seconds
        return True


def make_request():
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [],
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
        "scheme": "http",
    })


def test_rate_limit_blocks_requests_over_configured_threshold(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limit, "_client", fake)
    request = make_request()

    rate_limit.enforce_rate_limit(request, "login", "person@example.com", 2, 900)
    rate_limit.enforce_rate_limit(request, "login", "person@example.com", 2, 900)
    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_rate_limit(request, "login", "person@example.com", 2, 900)

    assert error.value.status_code == 429
    assert fake.expirations
    assert next(iter(fake.expirations.values())) == 900


def test_rate_limit_separates_different_identities(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limit, "_client", fake)
    request = make_request()

    rate_limit.enforce_rate_limit(request, "login", "one@example.com", 1, 900)
    rate_limit.enforce_rate_limit(request, "login", "two@example.com", 1, 900)
