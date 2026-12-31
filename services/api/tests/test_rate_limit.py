import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import rate_limit


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}

    def eval(self, script, number_of_keys, key, seconds):
        assert number_of_keys == 1
        assert script == rate_limit._RATE_LIMIT_SCRIPT
        self.values[key] = self.values.get(key, 0) + 1
        # Emulate the Lua script's TTL repair and first-hit expiry behavior.
        if self.values[key] == 1 or key not in self.expirations:
            self.expirations[key] = seconds
        return self.values[key]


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

    assert len(fake.values) == 2


def test_rate_limit_uses_one_atomic_redis_script(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limit, "_client", fake)

    rate_limit.enforce_rate_limit(make_request(), "upload", "account-1", 3, 600)

    assert len(fake.values) == 1
    assert next(iter(fake.expirations.values())) == 600


def test_rate_limit_fails_closed_when_redis_is_unavailable(monkeypatch):
    from redis.exceptions import RedisError

    class BrokenRedis:
        def eval(self, *args):
            raise RedisError("unavailable")

    monkeypatch.setattr(rate_limit, "_client", BrokenRedis())
    with pytest.raises(HTTPException) as error:
        rate_limit.enforce_rate_limit(make_request(), "login", "person@example.com", 2, 900)

    assert error.value.status_code == 503
