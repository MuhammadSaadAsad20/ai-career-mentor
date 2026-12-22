"""Errors the services raise. They know nothing about HTTP; app/main.py picks the status codes."""

from datetime import datetime


class AppError(Exception):
    code = "error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    code = "not_found"


class ConflictError(AppError):
    """The request is valid, but not in the interview's current state."""

    code = "conflict"


class LLMError(AppError):
    code = "llm_unavailable"


class InvalidTokenError(AppError):
    code = "invalid_token"


class CrossOriginError(AppError):
    code = "cross_origin"


class InvalidCSRFTokenError(AppError):
    code = "invalid_csrf_token"


class NotLoggedInError(AppError):
    code = "not_logged_in"


class InvalidCredentialsError(AppError):
    code = "invalid_credentials"


class EmailNotConfirmedError(AppError):
    code = "email_not_confirmed"


class RateLimitedError(AppError):
    code = "rate_limited"

    def __init__(self, message: str, retry_at: datetime):
        super().__init__(message)
        self.retry_at = retry_at
