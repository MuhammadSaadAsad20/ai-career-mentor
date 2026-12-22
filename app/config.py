"""All configuration, read from environment variables or .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    # Optional so that the app, the tests and the migrations can start without a key.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-5.6-luna"

    # The timeout applies to each attempt, so the longest wait is roughly
    # timeout * (retries + 1).
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)

    # Absolute, so starting the app from another folder cannot create a second, empty database.
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'career_mentor.db').as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
