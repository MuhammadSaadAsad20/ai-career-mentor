from urllib.parse import urlsplit

from fastapi import Request

from app.errors import CrossOriginError

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def require_same_origin(request: Request) -> None:
    """Refuse changes requested by another website through a Candidate's browser.

    Browsers always send Origin with cross-origin changes and do not let a page fake it. Tools
    such as curl send none, which is safe: they do not carry anybody's cookies.
    """
    origin = request.headers.get("origin")
    if request.method in SAFE_METHODS or origin is None:
        return
    if urlsplit(origin).netloc != request.headers.get("host"):
        raise CrossOriginError("Requests from other websites are not allowed.")
