from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration, read from environment variables and then .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,  # a blank line copied from .env.example means "not set"
        extra="ignore",  # .env also lists settings that later features read
    )

    # SecretStr keeps the password out of logs and error messages.
    database_url: SecretStr | None = None
    enforce_city_boundary: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
