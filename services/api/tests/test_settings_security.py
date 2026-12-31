import pytest
from pydantic import ValidationError

from app.config import Settings


def test_jwt_algorithm_cannot_be_overridden():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_algorithm="HS512")


@pytest.mark.parametrize("minutes", [0, -1, 1441])
def test_access_token_lifetime_must_be_between_one_minute_and_one_day(minutes):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, access_token_minutes=minutes)


@pytest.mark.parametrize("minutes", [1, 20, 1440])
def test_access_token_lifetime_accepts_safe_values(minutes):
    settings = Settings(_env_file=None, access_token_minutes=minutes)
    assert settings.access_token_minutes == minutes
