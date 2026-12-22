"""Logging in, staying logged in and logging out, through the API."""

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.main import app
from app.services import passwords
from tests.test_accounts import SAM, URL, assert_error, code_in

LOGIN = {"email": SAM["email"], "password": SAM["password"]}
WRONG = LOGIN | {"password": "wrong password!"}
ACCOUNT = "/api/v1/account"


@pytest.fixture
def device(client):
    """Another browser, with its own cookies."""

    def make(address="203.0.113.5", base_url="https://testserver") -> TestClient:
        return TestClient(
            app, base_url=base_url, client=(address, 50000), raise_server_exceptions=False
        )

    return make


@pytest.fixture
def account(client, mailbox):
    """Sam has a confirmed account, but is not logged in."""
    client.post(f"{URL}/signup", json=SAM)
    client.post(f"{URL}/verify-email", json={"token": code_in(mailbox.emails[0])})


def log_in(client, body=LOGIN, **options):
    return client.post(f"{URL}/login", json=body, **options)


def log_out(client):
    csrf = client.get(ACCOUNT).json()["csrf_token"]
    return client.post(f"{URL}/logout", headers={"X-CSRF-Token": csrf})


# Logging in and out


def test_logging_in_and_out(account, client):
    assert_error(client.get(ACCOUNT), 401, "not_logged_in")

    response = log_in(client, LOGIN | {"email": "SAM@Example.com"})
    assert response.status_code == 200
    body = client.get(ACCOUNT).json()
    assert body == response.json()
    assert (body["name"], body["email"]) == ("Sam", "sam@example.com")

    assert log_out(client).status_code == 204
    assert "__Host-session" not in client.cookies
    assert_error(client.get(ACCOUNT), 401, "not_logged_in")


def test_the_cookie_is_protected(account, client):
    name, *attributes = log_in(client).headers["set-cookie"].split("; ")
    assert name.startswith("__Host-session=")
    assert {a.lower() for a in attributes} == {
        "httponly", "secure", "samesite=lax", "path=/", "max-age=2592000",
    }


@pytest.mark.parametrize("host,secure", [
    ("http://localhost:8000", False),
    ("http://127.0.0.1:8000", False),
    ("http://career-mentor.example", True),
    ("http://localhost.evil.example", True),
])
def test_an_insecure_cookie_is_possible_only_on_this_computer(
    account, device, monkeypatch, host, secure
):
    monkeypatch.setenv("SECURE_COOKIES", "false")
    get_settings.cache_clear()
    browser = device(base_url=host)
    assert ("Secure" in log_in(browser).headers["set-cookie"]) is secure
    if not secure:
        assert browser.get(ACCOUNT).status_code == 200


def test_the_session_token_is_stored_only_as_a_hash(account, client, engine):
    log_in(client)
    with engine.connect() as db:
        [row] = db.execute(text("SELECT * FROM sessions")).all()
    assert client.cookies["__Host-session"] not in str(row)


def test_logging_out_ends_only_this_session_at_once(account, device):
    phone, laptop = device(), device()
    log_in(phone)
    log_in(laptop)
    stolen = phone.cookies["__Host-session"]
    log_out(phone)
    assert laptop.get(ACCOUNT).status_code == 200
    # A copy of the cookie does not work either.
    response = device().get(ACCOUNT, headers={"cookie": f"__Host-session={stolen}"})
    assert_error(response, 401, "not_logged_in")


def test_logging_in_again_replaces_this_browsers_session(account, client, device):
    csrf = log_in(client).json()["csrf_token"]
    old = client.cookies["__Host-session"]
    assert log_in(client, headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.cookies["__Host-session"] != old
    response = device().get(ACCOUNT, headers={"cookie": f"__Host-session={old}"})
    assert_error(response, 401, "not_logged_in")


@pytest.mark.parametrize("cookie", ["", "invented", "x" * 5000])
def test_an_invented_cookie_is_not_a_login(client, cookie):
    response = client.get(ACCOUNT, headers={"cookie": f"__Host-session={cookie}"})
    assert_error(response, 401, "not_logged_in")


# How long a session lasts


def test_a_session_ends_after_seven_days_without_use(account, client, clock):
    log_in(client)
    clock.advance(days=6, hours=23)
    assert client.get(ACCOUNT).status_code == 200
    clock.advance(days=6, hours=23)
    assert client.get(ACCOUNT).status_code == 200
    clock.advance(days=7)
    assert_error(client.get(ACCOUNT), 401, "not_logged_in")


def test_a_session_ends_after_thirty_days_even_if_used(account, client, clock):
    log_in(client)
    for _ in range(29):
        clock.advance(days=1)
        assert client.get(ACCOUNT).status_code == 200
    clock.advance(days=1)
    assert_error(client.get(ACCOUNT), 401, "not_logged_in")


# CSRF


@pytest.mark.parametrize("headers", [{}, {"X-CSRF-Token": "wrong"}, {"X-CSRF-Token": "é".encode()}])
def test_every_change_needs_the_csrf_token_while_logged_in(account, client, headers):
    log_in(client)
    for path, operations in client.get("/openapi.json").json()["paths"].items():
        for method in operations.keys() - {"get"}:
            url = path.replace("{interview_id}", "1").replace("{question_id}", "1")
            response = client.request(method, url, headers=headers)
            assert_error(response, 403, "invalid_csrf_token")
    assert client.get(ACCOUNT).status_code == 200


def test_another_sessions_csrf_token_does_not_work(account, device):
    phone, laptop = device(), device()
    log_in(phone)
    other = log_in(laptop).json()["csrf_token"]
    response = phone.post(f"{URL}/logout", headers={"X-CSRF-Token": other})
    assert_error(response, 403, "invalid_csrf_token")


def test_changes_work_with_the_csrf_token(account, client, llm, engine):
    csrf = log_in(client).json()["csrf_token"]
    open_transactions = []

    def look():
        with engine.connect() as db:
            open_transactions.append(db.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                "AND pid <> pg_backend_pid() AND state <> 'idle'"
            )).scalar())

    llm.during_call = look
    interview = {"candidate_name": "Sam", "role": "Engineer", "experience": 1}
    response = client.post("/api/v1/interviews", json=interview, headers={"X-CSRF-Token": csrf})
    assert response.status_code == 201
    # Checking the session must not leave a transaction open during the LLM call.
    assert open_transactions == [0]


# Wrong details


def test_a_wrong_password_and_an_unknown_address_look_the_same(account, client, monkeypatch):
    verified = []
    real = passwords._hasher.verify

    class Spy:
        def __getattr__(self, name):
            return getattr(PasswordHasher(), name)

        def verify(self, password_hash, password):
            verified.append(password_hash.split("$")[1:4])  # Type, version and settings.
            return real(password_hash, password)

    monkeypatch.setattr(passwords, "_hasher", Spy())
    wrong = log_in(client, WRONG)
    unknown = log_in(client, LOGIN | {"email": "nobody@example.com"})
    assert_error(wrong, 401, "invalid_credentials")
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    assert "set-cookie" not in wrong.headers
    # Equal hashing work, so the response time does not tell them apart.
    assert len(verified) == 2 and verified[0] == verified[1]


def test_the_password_behind_unknown_addresses_opens_nothing(client):
    body = {"email": "nobody@example.com", "password": "not a real password"}
    assert_error(log_in(client, body), 401, "invalid_credentials")


def test_an_unconfirmed_address_is_reported_only_after_the_right_password(client):
    client.post(f"{URL}/signup", json=SAM)
    assert_error(log_in(client, WRONG), 401, "invalid_credentials")
    response = log_in(client)
    assert_error(response, 403, "email_not_confirmed")
    assert "set-cookie" not in response.headers


def test_ten_failures_block_further_attempts_for_a_while(account, client, clock):
    for _ in range(10):
        assert_error(log_in(client, WRONG), 401, "invalid_credentials")
        clock.advance(minutes=1)
    refused = log_in(client)  # Even with the right password.
    assert_error(refused, 429, "rate_limited")
    assert refused.json()["error"]["retry_at"] == "2026-01-15T12:15:00Z"

    clock.advance(minutes=5)
    assert log_in(client).status_code == 200


def test_failures_are_counted_per_account_and_network(account, client, device):
    v6 = device("2001:db8:1:1::1")
    for _ in range(10):
        log_in(client, WRONG)
        log_in(v6, WRONG)
    assert_error(log_in(client), 429, "rate_limited")
    assert_error(log_in(client, LOGIN | {"email": "other@example.com"}), 401, "invalid_credentials")
    # The same IPv6 network, and then a different one.
    assert_error(log_in(device("2001:db8:1:1:ffff::2")), 429, "rate_limited")
    assert log_in(device("2001:db8:1:2::1")).status_code == 200
    assert log_in(device("198.51.100.7")).status_code == 200


def test_successful_logins_do_not_count(account, device):
    assert [log_in(device()).status_code for _ in range(12)] == [200] * 12


def test_simultaneous_guesses_cannot_pass_the_limit(account, device):
    with ThreadPoolExecutor(15) as pool:
        results = list(pool.map(lambda _: log_in(device(), WRONG).status_code, range(15)))
    assert sorted(results) == [401] * 10 + [429] * 5


# Password hashes


def test_an_old_hash_is_replaced_at_login(account, client, engine):
    old = PasswordHasher(memory_cost=8, time_cost=1, parallelism=1).hash(SAM["password"])
    with engine.begin() as db:
        db.execute(text("UPDATE accounts SET password_hash = :hash"), {"hash": old})

    def stored():
        with engine.connect() as db:
            return db.execute(text("SELECT password_hash FROM accounts")).scalar()

    log_in(client, WRONG)
    assert stored() == old
    assert log_in(client).status_code == 200
    assert "m=19456,t=2,p=1" in stored()
    log_out(client)
    assert log_in(client).status_code == 200


def test_a_password_changed_during_login_does_not_let_the_old_one_in(
    account, client, engine, monkeypatch
):
    real = passwords.verify_password

    def change_meanwhile(password_hash, password):
        result = real(password_hash, password)
        with engine.begin() as db:
            db.execute(text("UPDATE accounts SET password_hash = 'changed'"))
        return result

    monkeypatch.setattr("app.services.sessions.verify_password", change_meanwhile)
    assert_error(log_in(client), 401, "invalid_credentials")


# Logs


def test_logs_have_no_private_data(account, client, caplog):
    caplog.set_level(logging.DEBUG)
    log_in(client, WRONG)
    csrf = log_in(client).json()["csrf_token"]
    token = client.cookies["__Host-session"]
    log_out(client)
    for private in ("sam@", SAM["password"], WRONG["password"], csrf, token):
        assert private not in caplog.text
