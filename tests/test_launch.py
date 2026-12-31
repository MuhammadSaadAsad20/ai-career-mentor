"""What changes when the app is a public website instead of running on somebody's computer."""

import json
import logging
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
import sentry_sdk
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sentry_sdk.transport import Transport
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import build_engine, get_db
from app.emails import Email, SMTPSender
from app.error_reports import start_error_reports
from app.main import app
from app.services import passwords
from app.services.cleanup import UNCONFIRMED_ACCOUNTS_KEPT
from app.services.rate_limits import LONGEST_WINDOW
from app.services.sessions import MAX_AGE, MAX_IDLE
from tests.databases import ROOT
from tests.test_accounts import SAM, assert_error
from tests.test_accounts import URL as AUTH
from tests.test_web import dist  # noqa: F401 (a fixture)

PUBLIC = {
    "APP_URL": "https://mentor.example",
    "SECURE_COOKIES": "true",
    "OPENAI_API_KEY": "sk-not-real",
    "SMTP_HOST": "smtp.example",
    "SMTP_PORT": "465",
    "SMTP_TLS": "true",
    "SMTP_USERNAME": "resend",
    "SMTP_PASSWORD": "hunter2",
    "EMAIL_FROM": "Mentor <hello@mentor.example>",
    "CONTACT_EMAIL": "privacy@mentor.example",
    "CLIENT_IP_HEADER": "cf-connecting-ip",
}


@pytest.fixture
def public(monkeypatch):
    for name, value in PUBLIC.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


# Settings


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_URL", "http://mentor.example"),
        ("SECURE_COOKIES", "false"),
        ("OPENAI_API_KEY", ""),
        ("SMTP_USERNAME", ""),
        ("SMTP_PASSWORD", ""),
        ("SMTP_TLS", "false"),
        ("EMAIL_FROM", "Mentor <no-reply@localhost>"),
        ("CONTACT_EMAIL", ""),
        ("CLIENT_IP_HEADER", ""),
    ],
)
def test_a_public_website_refuses_to_start_half_configured(public, monkeypatch, name, value):
    assert Settings().is_public
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=name) as error:
        Settings()
    assert "hunter2" not in str(error.value)


@pytest.mark.parametrize("url", ["http://localhost:8000", "http://127.0.0.1:8001"])
def test_the_app_on_this_computer_needs_none_of_that(url):
    assert not Settings(app_url=url).is_public


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_addresses_from_hosting_providers_work(scheme):
    settings = Settings(database_url=f"{scheme}://user:p%40ss@db:5432/mentor")
    assert settings.database_url == "postgresql+psycopg://user:p%40ss@db:5432/mentor"


# Pages


def test_browsers_are_told_to_use_https_only_on_the_real_website(
    client, dist, public, monkeypatch
):
    assert "max-age" in client.get("/").headers["strict-transport-security"]
    monkeypatch.setenv("APP_URL", "http://localhost:8000")
    get_settings.cache_clear()
    assert "strict-transport-security" not in client.get("/").headers


def test_the_documentation_page_is_closed_only_on_the_real_website(client, public, monkeypatch):
    assert_error(client.get("/docs"), 404, "http_error")
    monkeypatch.setenv("APP_URL", "http://localhost:8000")
    get_settings.cache_clear()
    assert "swagger" in client.get("/docs").text


def test_the_privacy_page_shows_the_contact_address_without_a_login(client, public, monkeypatch):
    assert client.get("/api/v1/site").json() == {"contact_email": "privacy@mentor.example"}
    monkeypatch.setenv("APP_URL", "http://localhost:8000")
    monkeypatch.setenv("CONTACT_EMAIL", "")
    get_settings.cache_clear()
    assert client.get("/api/v1/site").json() == {"contact_email": None}


def test_the_privacy_page_states_the_real_periods():
    shown = json.loads((ROOT / "web" / "src" / "retention.json").read_text())
    assert {name: timedelta(days=days) for name, days in shown.items()} == {
        "unconfirmed_account_days": UNCONFIRMED_ACCOUNTS_KEPT,
        "login_days": MAX_AGE,
        "unused_login_days": MAX_IDLE,
        "attempt_days": LONGEST_WINDOW,
    }


def test_readiness_depends_on_the_database_and_health_does_not(client):
    assert client.get("/health/ready").json() == {"status": "ready"}

    def unreachable():
        with Session(build_engine("postgresql+psycopg://nobody@127.0.0.1:1/unused")) as db:
            yield db

    app.dependency_overrides[get_db] = unreachable
    assert_error(client.get("/health/ready"), 503, "database_unavailable")
    assert client.get("/health").json() == {"status": "healthy"}


# Visitors


def wrong_login(client, **headers):
    body = {"email": "sam@example.com", "password": "wrong"}
    return client.post(f"{AUTH}/login", json=body, headers=headers).status_code


def test_behind_a_proxy_visitors_are_told_apart(client, public):
    first, second = {"CF-Connecting-IP": "198.51.100.1"}, {"CF-Connecting-IP": "198.51.100.2"}
    assert [wrong_login(client, **first) for _ in range(11)] == [401] * 10 + [429]
    assert wrong_login(client, **second) == 401


def test_other_address_headers_are_ignored(client, public):
    real = {"CF-Connecting-IP": "198.51.100.1"}
    fakes = [real | {"X-Forwarded-For": f"203.0.113.{n}"} for n in range(11)]
    assert [wrong_login(client, **headers) for headers in fakes] == [401] * 10 + [429]


def test_without_a_proxy_no_header_is_believed(client):
    fakes = [{"CF-Connecting-IP": f"198.51.100.{n}"} for n in range(11)]
    assert [wrong_login(client, **headers) for headers in fakes] == [401] * 10 + [429]


def test_one_network_can_request_twenty_emails_an_hour(device, mailbox, clock):
    office, elsewhere = device("203.0.113.5"), device("203.0.113.6")

    def request(browser, number):
        path = ["signup", "resend-verification", "forgot-password"][number % 3]
        email = {"email": f"p{number}@example.com"}
        return browser.post(f"{AUTH}/{path}", json=SAM | email if path == "signup" else email)

    assert {request(office, n).status_code for n in range(20)} == {202}
    sent = len(mailbox.emails)
    for number in (20, 21, 22):
        assert_error(request(office, number), 429, "rate_limited")
    assert len(mailbox.emails) == sent
    assert request(elsewhere, 23).status_code == 202
    clock.advance(hours=1)
    assert request(office, 24).status_code == 202


def test_many_simultaneous_logins_do_not_need_more_memory():
    """Each thread that hashes keeps 19 MiB, and the server has 512."""
    used = set()

    class Recorder:
        def hash(self, _password):
            used.add(threading.get_ident())
            time.sleep(0.01)

    with pytest.MonkeyPatch.context() as patch, ThreadPoolExecutor(40) as visitors:
        patch.setattr(passwords, "_hasher", Recorder())
        list(visitors.map(passwords.hash_password, ["correct horse"] * 80))
    assert 1 < len(used) <= 4


# Email


def test_the_mail_password_is_sent_only_over_verified_tls(monkeypatch):
    calls = []

    class FakeServer:
        def __init__(self, host, port, *, context, **_):
            calls.append((host, port, context.verify_mode, context.check_hostname))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def login(self, username, password):
            calls.append((username, password))

        def send_message(self, _message):
            calls.append("sent")

    monkeypatch.setattr("smtplib.SMTP_SSL", FakeServer)
    settings = Settings(
        smtp_host="mail", smtp_port=465, smtp_tls=True, smtp_username="us", smtp_password="hunter2"
    )
    SMTPSender(settings).send(Email("sam@example.com", "Hello", "Hello"))
    assert calls == [("mail", 465, ssl.CERT_REQUIRED, True), ("us", "hunter2"), "sent"]

    with pytest.raises(ValidationError, match="unencrypted"):
        Settings(smtp_username="us", smtp_password="hunter2")


# Error reports


@pytest.fixture
def reports():
    """Everything that would be sent to Sentry, as the text that would leave this server."""
    sent = []

    class Catch(Transport):
        def capture_envelope(self, envelope):
            sent.append(envelope.serialize().decode())

    dsn = "https://key@sentry.invalid/1"
    settings = Settings(sentry_dsn=dsn, render_git_commit="abc123")
    start_error_reports(settings, transport=Catch)
    yield sent
    sentry_sdk.init()  # Without an address, nothing is reported any more.


def test_an_unexpected_error_is_reported_without_any_data(client, reports):
    def broken():
        secret_answer = "my secret answer"
        raise RuntimeError(f"cannot handle {secret_answer}")

    app.dependency_overrides[get_db] = broken
    # A real server logs what escapes the app. The test client does not.
    with pytest.raises(RuntimeError) as error:
        TestClient(app).post(
            f"{AUTH}/login",
            json={"email": "sam@example.com", "password": "correct horse"},
            cookies={"__Host-session": "token123"},
        )
    logging.getLogger("uvicorn.error").error(
        "Exception in ASGI application\n", exc_info=error.value
    )

    [report] = reports
    assert '"RuntimeError"' in report
    assert '"broken"' in report  # Where it happened.
    assert "abc123" in report
    for private in ("secret answer", "sam@example.com", "correct horse", "token123"):
        assert private not in report


def test_our_own_error_messages_are_reported_and_others_lose_their_values(reports):
    logging.getLogger("app.emails").error("email_failed error=%s", "TimeoutError")
    logging.getLogger("library").error("cannot send to %s", "sam@example.com")
    logging.getLogger("app.emails").warning("not important")
    ours, other = reports
    assert "email_failed" in ours and "TimeoutError" in ours
    assert "cannot send to" in other and "sam@example.com" not in other


def test_without_an_address_nothing_is_reported(monkeypatch):
    monkeypatch.setattr(sentry_sdk, "init", lambda **_: pytest.fail("started"))
    start_error_reports(Settings(sentry_dsn=""))
