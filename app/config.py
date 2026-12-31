"""All configuration, read from environment variables or .env."""

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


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
    # A real mail server needs all three. TLS starts at once, which is usually port 465.
    smtp_tls: bool = False
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None

    # Where people open the web app. Links in emails start with it.
    app_url: str = "http://localhost:8000"

    # Shown on the privacy page, for questions about personal data.
    contact_email: str | None = None

    # Browsers send Secure cookies only over HTTPS. Most also allow http://localhost, but Safari
    # does not. Turning this off has an effect only on this computer: see app/routes/session.py.
    secure_cookies: bool = True

    # The request header in which the hosting provider puts the visitor's network address. Name
    # only one that the provider always overwrites, because visitors can send any header.
    client_ip_header: str | None = None

    # Where to report errors. Without it they are only logged. See app/error_reports.py.
    sentry_dsn: str | None = None
    render_git_commit: str | None = None  # Set by Render. Says which version had an error.

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, url: str) -> str:
        # Hosting providers leave out the name of the Python driver.
        scheme, separator, rest = url.partition("://")
        if not separator or scheme not in {"postgresql+psycopg", "postgresql", "postgres"}:
            # Do not quote the URL: it can contain a password.
            raise ValueError("DATABASE_URL must start with postgresql://")
        return f"postgresql+psycopg://{rest}"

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

    @model_validator(mode="after")
    def protect_email_password(self) -> "Settings":
        if self.smtp_password and not self.smtp_tls:
            raise ValueError("SMTP_PASSWORD would be sent unencrypted. Set SMTP_TLS=true")
        return self

    @model_validator(mode="after")
    def require_launch_settings(self) -> "Settings":
        """The defaults suit this computer. On a real website, each would be a quiet failure."""
        if not self.is_public:
            return self
        problems = {
            "APP_URL must start with https://": not self.app_url.startswith("https://"),
            "SECURE_COOKIES must be true": not self.secure_cookies,
            "OPENAI_API_KEY is missing": not (
                self.openai_api_key and self.openai_api_key.get_secret_value()
            ),
            "SMTP_TLS must be true": not self.smtp_tls,
            "SMTP_USERNAME or SMTP_PASSWORD is missing": not (
                self.smtp_username
                and self.smtp_password
                and self.smtp_password.get_secret_value()
            ),
            "EMAIL_FROM needs your own domain": "@localhost" in self.email_from,
            "CONTACT_EMAIL is missing": "@" not in (self.contact_email or ""),
            "CLIENT_IP_HEADER is missing": not self.client_ip_header,
        }
        if found := [message for message, is_problem in problems.items() if is_problem]:
            raise ValueError("Not ready for a public website: " + "; ".join(found))
        return self

    @property
    def is_public(self) -> bool:
        """Whether this is a real website, rather than the app on somebody's own computer."""
        return urlsplit(self.app_url).hostname not in LOCAL_HOSTS

    @property
    def price(self) -> Price:
        return MODEL_PRICES[self.openai_model]


@lru_cache
def get_settings() -> Settings:
    return Settings()
