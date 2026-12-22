"""All configuration, read from environment variables or .env."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", extra="ignore", hide_input_in_errors=True
    )

    # Optional so that the app, the tests and the migrations can start without a key.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-5.6-luna"

    # The timeout applies to each attempt, so the longest wait is roughly
    # timeout * (retries + 1).
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)

    # The default matches compose.yaml. 127.0.0.1 rather than localhost, because Windows tries
    # IPv6 first and waits for it to fail.
    database_url: str = (
        "postgresql+psycopg://career_mentor:career_mentor@127.0.0.1:5432/career_mentor"
    )

    # The defaults match the local mailbox in compose.yaml, which never delivers anything.
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    email_from: str = "AI Career Mentor <no-reply@localhost>"

    # Browsers send Secure cookies only over HTTPS. Most also allow http://localhost, but Safari
    # does not. Turning this off has an effect only on this computer: see app/routes/session.py.
    secure_cookies: bool = True

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, url: str) -> str:
        if not url.startswith("postgresql+psycopg://"):
            # Do not quote the URL: it can contain a password.
            raise ValueError("DATABASE_URL must start with postgresql+psycopg://")
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
