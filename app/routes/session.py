"""The session cookie, and finding out who is logged in."""

import ipaddress
import secrets
from typing import Annotated

from fastapi import Depends, Header, Request, Response

from app.config import LOCAL_HOSTS, get_settings
from app.errors import InvalidCSRFTokenError, NotLoggedInError
from app.models import Account, LoginSession
from app.routes.dependencies import Db, Now
from app.routes.origin import SAFE_METHODS
from app.services import sessions as service


def cookie_settings(request: Request) -> dict:
    # Turning Secure off works only on this computer, so a wrong setting cannot weaken a real site.
    secure = get_settings().secure_cookies or request.url.hostname not in LOCAL_HOSTS
    return {
        # With the __Host- prefix, browsers refuse a cookie set by another subdomain or over HTTP.
        "key": "__Host-session" if secure else "session",
        "secure": secure,
        "httponly": True,
        "samesite": "lax",
        "path": "/",
    }


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    max_age = int(service.MAX_AGE.total_seconds())
    response.set_cookie(value=token, max_age=max_age, **cookie_settings(request))


def clear_session_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(**cookie_settings(request))


def session_token(request: Request) -> str | None:
    return request.cookies.get(cookie_settings(request)["key"])


def find_current_session(
    request: Request,
    db: Db,
    clock: Now,
    x_csrf_token: Annotated[
        str | None, Header(description="Required for changes while logged in")
    ] = None,
) -> LoginSession | None:
    """Runs for every API request. While logged in, every change needs the CSRF token.

    The cookie alone does not prove that our own page sent the request, because browsers attach
    it automatically. Another website cannot read the CSRF token, so it cannot send it.
    """
    token = session_token(request)
    session = service.find_session(db, clock, token) if token else None
    if session is not None and request.method not in SAFE_METHODS:
        if not secrets.compare_digest(
            session.csrf_token.encode(), (x_csrf_token or "").encode()
        ):
            raise InvalidCSRFTokenError("The X-CSRF-Token header is missing or wrong.")
    return session


def require_session(
    session: Annotated[LoginSession | None, Depends(find_current_session)],
) -> LoginSession:
    if session is None:
        raise NotLoggedInError("Log in to continue.")
    return session


CurrentSession = Annotated[LoginSession, Depends(require_session)]


def require_account(session: CurrentSession) -> Account:
    return session.account


CurrentAccount = Annotated[Account, Depends(require_account)]


def network_address(request: Request) -> str:
    """Whose failed logins and requested emails to count together."""
    host = request.client.host if request.client else "unknown"
    # Behind a proxy, that is the proxy's own address, the same for every visitor.
    if header := get_settings().client_ip_header:
        host = request.headers.get(header, host).strip()
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if address.version == 6:
        # One household or server usually has a whole /64 block, so count it as one.
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)
