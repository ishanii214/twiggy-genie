from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["gemini", "groq", "openrouter"]


class Settings(BaseSettings):
    """Typed configuration, read from environment variables and then .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,  # a blank line copied from .env.example means "not set"
        extra="ignore",  # .env also lists settings that later features read
    )

    # SecretStr keeps passwords and API keys out of logs and error messages.
    database_url: SecretStr | None = None
    enforce_city_boundary: bool = False

    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None

    llm_primary_provider: LLMProvider | None = None
    llm_primary_model: str | None = None
    llm_fallback_provider: LLMProvider | None = None
    llm_fallback_model: str | None = None

    llm_primary_rpm: int | None = None
    llm_primary_rpd: int | None = None
    llm_primary_tpm: int | None = None
    llm_fallback_rpm: int | None = None
    llm_fallback_rpd: int | None = None
    llm_fallback_tpm: int | None = None

    def api_key_for(self, provider: LLMProvider) -> str | None:
        key = {
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key,
        }[provider]
        return key.get_secret_value() if key else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
