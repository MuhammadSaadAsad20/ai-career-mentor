"""Run with: uvicorn app.main:app --reload"""

import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.config import get_settings
from app.error_reports import start_error_reports
from app.errors import (
    AppError,
    ConflictError,
    CrossOriginError,
    DailyLimitError,
    EmailNotConfirmedError,
    EvaluationLimitError,
    InvalidCredentialsError,
    InvalidCSRFTokenError,
    InvalidTokenError,
    LLMError,
    NotFoundError,
    NotLoggedInError,
    RateLimitedError,
    SpendingCapError,
)
from app.routes import account, auth, interviews, site
from app.routes.dependencies import Db
from app.routes.origin import require_same_origin
from app.routes.session import find_current_session
from app.web import router as web_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Refuse to start with wrong settings, rather than fail on a request later.
    start_error_reports(get_settings())
    yield


app = FastAPI(
    lifespan=lifespan,
    title="AI Career Mentor",
    description="Practise job interviews and get AI-assisted feedback.",
    version="1.0.0",
    docs_url=None,  # See api_docs below.
    redoc_url=None,
)

# These checks run for every endpoint, so a new one cannot forget them.
api = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_same_origin), Depends(find_current_session)],
)
api.include_router(auth.router)
api.include_router(account.router)
api.include_router(interviews.router)
api.include_router(site.router)
app.include_router(api)

STATUS_CODES = {
    InvalidTokenError: 400,
    InvalidCredentialsError: 401,
    NotLoggedInError: 401,
    CrossOriginError: 403,
    EmailNotConfirmedError: 403,
    InvalidCSRFTokenError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    RateLimitedError: 429,
    DailyLimitError: 429,
    EvaluationLimitError: 429,
    LLMError: 502,
    SpendingCapError: 503,
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
    **extra,
) -> JSONResponse:
    error = {"code": code, "message": message, **extra}
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


@app.exception_handler(AppError)
def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    extra = {}
    if isinstance(exc, RateLimitedError):
        extra["retry_at"] = exc.retry_at.isoformat().replace("+00:00", "Z")
    return error_response(STATUS_CODES[type(exc)], exc.code, exc.message, **extra)


@app.exception_handler(RequestValidationError)
def handle_invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # Leave out pydantic's "input" field, which would echo the candidate's text back.
    details = [
        {"field": list(error["loc"]), "message": error["msg"].removeprefix("Value error, ")}
        for error in exc.errors()
    ]
    return error_response(422, "invalid_request", "The request is not valid.", details=details)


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
    """The app is running. The hosting provider restarts it if this stops answering."""
    return {"status": "healthy"}


@app.get("/health/ready", tags=["health"], response_model=dict[str, str])
def readiness_check(db: Db):
    """The app can also reach its database. For monitoring: a restart would not repair that."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return error_response(503, "database_unavailable", "The database cannot be reached.")
    return {"status": "ready"}


@app.get("/docs", include_in_schema=False)
def api_docs():
    # This page loads scripts from another website, which could then act as a logged-in visitor.
    if get_settings().is_public:
        raise HTTPException(404, "Not Found")
    return get_swagger_ui_html(openapi_url=app.openapi_url, title=app.title)


# Last, because it answers every address that nothing above did.
app.include_router(web_router)
