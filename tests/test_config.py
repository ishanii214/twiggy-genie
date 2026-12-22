import pytest
from pydantic import ValidationError

from app.config import Settings


def test_blank_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ENFORCE_CITY_BOUNDARY", "")

    settings = Settings(_env_file=None)

    assert settings.database_url is None
    assert settings.enforce_city_boundary is False


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("ENFORCE_CITY_BOUNDARY", "true")

    assert Settings(_env_file=None).enforce_city_boundary is True


def test_invalid_boolean_is_rejected(monkeypatch):
    monkeypatch.setenv("ENFORCE_CITY_BOUNDARY", "maybe")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_database_password_is_hidden_from_output(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:hunter2@host/db")

    assert "hunter2" not in repr(Settings(_env_file=None))


def test_env_example_loads_cleanly():
    settings = Settings(_env_file=".env.example")

    assert settings.enforce_city_boundary is False
