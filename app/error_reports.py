"""Reports errors to Sentry, so that the owner hears about them without reading logs.

A report says what kind of error happened and where in the code, never with which data. Error
messages and variables can contain a candidate's answer or address, so they stay on the server.
"""

import logging

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from app.config import Settings

EVENT_FIELDS = {"event_id", "timestamp", "level", "platform", "release", "environment", "logger"}
FRAME_FIELDS = {"filename", "function", "module", "lineno", "in_app"}


def start_error_reports(settings: Settings, **options) -> None:
    if not settings.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        release=settings.render_git_commit,
        # Everything logged as an error is reported, which includes every unexpected exception.
        # Sentry's other integrations would also collect requests and calls to OpenAI.
        auto_enabling_integrations=False,
        integrations=[
            LoggingIntegration(level=None, breadcrumb_level=None, event_level=logging.ERROR)
        ],
        max_breadcrumbs=0,
        max_request_body_size="never",
        before_send=without_data,
        **options,
    )


def without_data(event: dict, _hint: dict) -> dict:
    """Keep only what is listed here, so that a new version of the library cannot add more."""
    safe = {name: value for name, value in event.items() if name in EVENT_FIELDS}
    if "logentry" in event:
        # Our own log messages are written without private data. From other code, keep only the
        # text in the source, without the values that were filled in.
        ours = event.get("logger", "").startswith("app.")
        fields = {"message", "formatted", "params"} if ours else {"message"}
        safe["logentry"] = {k: v for k, v in event["logentry"].items() if k in fields}
    if "exception" in event:
        safe["exception"] = {"values": [_without_message(e) for e in event["exception"]["values"]]}
    return safe


def _without_message(error: dict) -> dict:
    frames = (error.get("stacktrace") or {}).get("frames", [])
    return {
        "type": error.get("type"),
        "module": error.get("module"),
        "stacktrace": {
            "frames": [{k: v for k, v in f.items() if k in FRAME_FIELDS} for f in frames]
        },
    }
