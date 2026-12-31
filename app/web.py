"""Serves the built web app (web/dist) from the same origin as the API.

One origin means no CORS, and a session cookie that no other website's page can use.
"""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.routing import APIRoute
from starlette.routing import Match

from app.config import PROJECT_ROOT, get_settings

DIST = PROJECT_ROOT / "web" / "dist"

PAGE_HEADERS = {
    # Allow only our own files, so text that slips through as HTML cannot run or load anything.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    # Always ask for the newest page. It names the current scripts, which never change.
    "Cache-Control": "no-cache",
}
# For the real website only: from the first visit on, browsers refuse to open it without HTTPS.
HTTPS_ONLY = {"Strict-Transport-Security": "max-age=31536000"}
# Their names contain a hash of their contents.
ASSET_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "public, max-age=31536000, immutable",
}


class WebRoute(APIRoute):
    def matches(self, scope):
        """Leave wrong API addresses and methods to the API's own errors."""
        if scope["path"] == "/api" or scope["path"].startswith("/api/"):
            return Match.NONE, {}
        return super().matches(scope)


router = APIRouter(include_in_schema=False, route_class=WebRoute)


@router.api_route("/{path:path}", methods=["GET", "HEAD"])
def web_app(path: str) -> Response:
    """Return a built file, or the page itself, whose router then handles the address."""
    file = (DIST / path).resolve()
    if path and file.is_relative_to(DIST.resolve()) and file.is_file():
        is_asset = path.startswith("assets/")
        return FileResponse(file, headers=ASSET_HEADERS if is_asset else PAGE_HEADERS)
    if path.startswith("assets/"):
        raise HTTPException(404, "Not Found")

    page = DIST / "index.html"
    if not page.is_file():
        return Response(
            "The web app is not built yet. In the web folder, run: npm ci && npm run build",
            status_code=503,
            media_type="text/plain",
        )
    return FileResponse(page, headers=PAGE_HEADERS | (HTTPS_ONLY if get_settings().is_public else {}))
