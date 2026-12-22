"""Errors the services raise. They know nothing about HTTP; app/main.py picks the status codes."""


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
