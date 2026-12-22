"""Run with: uvicorn app.main:app --reload"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.errors import AppError, ConflictError, LLMError, NotFoundError
from app.routes import interviews

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(
    title="AI Career Mentor",
    description="Practise job interviews and get AI-assisted feedback.",
    version="1.0.0",
)
app.include_router(interviews.router, prefix="/api/v1")

STATUS_CODES = {NotFoundError: 404, ConflictError: 409, LLMError: 502}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


@app.exception_handler(AppError)
def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    return error_response(STATUS_CODES[type(exc)], exc.code, exc.message)


@app.exception_handler(RequestValidationError)
def handle_invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # Leave out pydantic's "input" field, which would echo the candidate's text back.
    details = [{"field": list(error["loc"]), "message": error["msg"]} for error in exc.errors()]
    return error_response(422, "invalid_request", "The request is not valid.", details)


@app.exception_handler(HTTPException)
def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    # Raised by the framework itself, for example for an unknown URL.
    return error_response(exc.status_code, "http_error", str(exc.detail), headers=exc.headers)


@app.exception_handler(Exception)
def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    # The server still logs the traceback after this response is sent.
    return error_response(500, "internal_error", "Something went wrong.")


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}
