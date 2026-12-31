"""All configuration, read from environment variables or .env."""

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: Decimal
    cached_input: Decimal
    cache_write: Decimal
    output: Decimal


# From https://developers.openai.com/api/docs/pricing on 31 December 2026, standard processing.
# The app refuses to start with a model that is not here, because the spending cap needs a price.
MODEL_PRICES = {
    "gpt-5.6-luna": Price(
        input=Decimal("0.20"),
        cached_input=Decimal("0.02"),
        cache_write=Decimal("0.25"),
        output=Decimal("1.20"),
    ),
}

# A reserved LLM call older than this was interrupted by a crash. It must be longer than any call.
LLM_CALL_EXPIRES_MINUTES = 10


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

    # Reaching it stops new interviews, but started ones can still be finished.
    monthly_spending_cap_usd: Decimal = Field(default=Decimal(10), ge=0)

    # The default matches compose.yaml. 127.0.0.1 rather than localhost, because Windows tries
    # IPv6 first and waits for it to fail.
    database_url: str = (
        "postgresql+psycopg://career_mentor:career_mentor@127.0.0.1:5432/career_mentor"
    )

    # The defaults match the local mailbox in compose.yaml, which never delivers anything.
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    email_from: str = "AI Career Mentor <no-reply@localhost>"

    # Where people open the web app. Links in emails start with it.
    app_url: str = "http://localhost:8000"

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

    @field_validator("app_url")
    @classmethod
    def require_web_address(cls, url: str) -> str:
        if not url.startswith(("http://", "https://")):
            raise ValueError("APP_URL must start with http:// or https://")
        return url.rstrip("/")

    @field_validator("openai_model")
    @classmethod
    def require_price(cls, model: str) -> str:
        if model not in MODEL_PRICES:
            raise ValueError("OPENAI_MODEL has no price in MODEL_PRICES in app/config.py")
        return model

    @model_validator(mode="after")
    def require_short_calls(self) -> "Settings":
        longest = self.llm_timeout_seconds * (self.llm_max_retries + 1)
        if longest > LLM_CALL_EXPIRES_MINUTES * 60 / 2:
            raise ValueError("LLM_TIMEOUT_SECONDS * (LLM_MAX_RETRIES + 1) must be at most 300")
        return self

    @property
    def price(self) -> Price:
        return MODEL_PRICES[self.openai_model]


@lru_cache
def get_settings() -> Settings:
    return Settings()
