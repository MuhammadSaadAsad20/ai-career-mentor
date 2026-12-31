"""Check the live website from outside, after a deployment: python scripts/check_site.py URL

It creates nothing and costs nothing. It tries to log in eleven times with a made-up address, so
only this one address is refused for the next 15 minutes.
"""

import json
import sys
import uuid
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ShowRedirects(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


opener = build_opener(ShowRedirects)


def call(url: str, body: dict | None = None, **headers: str):
    """Return the status, the headers and the text, also for errors."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "check_site"} | headers
    try:
        with opener.open(Request(url, data, headers), timeout=30) as response:
            return response.status, response.headers, response.read().decode()
    except HTTPError as error:
        return error.code, error.headers, error.read().decode()


def fake_visitors_are_noticed(site: str) -> bool:
    """Pretend to be another visitor on every attempt. The login limit must still count to ten."""
    email = f"check-{uuid.uuid4().hex}@example.com"
    statuses = []
    for number in range(11):
        address = f"198.51.100.{number + 1}"
        pretend = {
            "X-Forwarded-For": address,
            "CF-Connecting-IP": address,
            "True-Client-IP": address,
            "X-Real-IP": address,
        }
        statuses.append(
            call(f"{site}/api/v1/auth/login", {"email": email, "password": "wrong"}, **pretend)[0]
        )
    return statuses == [401] * 10 + [429]


def main(site: str) -> bool:
    site = site.rstrip("/")
    page_status, page, text = call(site)
    checks = {
        "The app runs": call(f"{site}/health")[0] == 200,
        "It reaches its database": call(f"{site}/health/ready")[0] == 200,
        "The web app opens": page_status == 200 and '<div id="root">' in text,
        "Only our own scripts may run": "script-src 'self'"
        in page.get("Content-Security-Policy", ""),
        "The API documentation is closed": call(f"{site}/docs")[0] == 404,
        "Interviews need a login": call(f"{site}/api/v1/interviews")[0] == 401,
        "Visitors cannot fake their network address": fake_visitors_are_noticed(site),
    }
    if site.startswith("https://"):
        plain_status, plain, _ = call(f"http://{urlsplit(site).netloc}/")
        checks["Browsers must use HTTPS"] = "max-age" in page.get("Strict-Transport-Security", "")
        checks["HTTP leads to HTTPS"] = plain_status in {301, 302, 307, 308} and plain.get(
            "Location", ""
        ).startswith("https://")
    for name, passed in checks.items():
        print(f"{'ok  ' if passed else 'FAIL'}  {name}")
    return all(checks.values())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(0 if main(sys.argv[1]) else 1)
