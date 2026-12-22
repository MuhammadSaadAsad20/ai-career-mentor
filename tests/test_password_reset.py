"""Resetting a forgotten password through the API."""

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.services import passwords
from tests.conftest import code_in, log_in
from tests.test_accounts import SAM, URL, assert_error

NEW_PASSWORD = "a brand new password"
OLD = {"email": SAM["email"], "password": SAM["password"]}
NEW = OLD | {"password": NEW_PASSWORD}


@pytest.fixture
def sam(candidate, mailbox):
    """Sam's logged-in browser. Signing up used one of the three emails allowed per hour."""
    browser = candidate("Sam")
    assert mailbox.emails == []
    return browser


@pytest.fixture
def forget(client):
    return lambda email=SAM["email"]: client.post(f"{URL}/forgot-password", json={"email": email})


@pytest.fixture
def reset(client):
    return lambda token, password=NEW_PASSWORD: client.post(
        f"{URL}/reset-password", json={"token": token, "password": password}
    )


@pytest.fixture
def try_login(device):
    return lambda details: device().post(f"{URL}/login", json=details)


def test_a_reset_replaces_the_password_and_logs_out_every_device(
    sam, candidate, device, forget, reset, mailbox, try_login
):
    phone = device()
    log_in(phone, OLD)
    eve = candidate("Eve")

    assert forget("SAM@example.com").status_code == 202
    assert mailbox.emails[0].to == "sam@example.com"
    # Asking alone changes nothing, because anybody can ask.
    assert sam.get("/api/v1/account").status_code == 200
    assert try_login(OLD).status_code == 200

    assert reset(code_in(mailbox.emails[0])).status_code == 200
    for browser in (sam, phone):
        assert_error(browser.get("/api/v1/account"), 401, "not_logged_in")
    assert_error(try_login(OLD), 401, "invalid_credentials")
    assert try_login(NEW).status_code == 200
    assert eve.get("/api/v1/account").status_code == 200


def test_interviews_survive_a_reset(sam, device, forget, reset, mailbox):
    interview = sam.post("/api/v1/interviews", json={"role": "Engineer", "experience": 1}).json()
    forget()
    reset(code_in(mailbox.emails[0]))
    browser = device()
    log_in(browser, NEW)
    assert browser.get(f"/api/v1/interviews/{interview['id']}").json() == interview


# Codes


def test_a_code_works_once(sam, forget, reset, mailbox, try_login):
    forget()
    code = code_in(mailbox.emails[0])
    choices = [f"new password number {n}" for n in range(5)]
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda p: reset(code, p).status_code, choices))
    assert sorted(results) == [200, 400, 400, 400, 400]
    winner = choices[results.index(200)]
    assert try_login(OLD | {"password": winner}).status_code == 200


def test_a_code_lasts_one_hour(sam, forget, reset, mailbox, clock):
    forget()
    clock.advance(minutes=59, seconds=59)
    forget()
    first, second = map(code_in, mailbox.emails)
    replaced = reset(first)
    assert_error(replaced, 400, "invalid_token")
    clock.advance(hours=1)
    # Expired, replaced and invented codes cannot be told apart.
    assert reset(second).json() == replaced.json() == reset("invented").json()


def test_a_code_still_works_just_before_it_expires(sam, forget, reset, mailbox, clock):
    forget()
    clock.advance(minutes=59, seconds=59)
    assert reset(code_in(mailbox.emails[0])).status_code == 200


def test_a_newer_code_cancels_the_older_one(sam, forget, reset, mailbox):
    forget()
    forget()
    old, new = map(code_in, mailbox.emails)
    assert_error(reset(old), 400, "invalid_token")
    assert reset(new).status_code == 200


def test_codes_work_only_for_their_own_purpose(sam, client, forget, reset, mailbox, try_login):
    client.post(f"{URL}/signup", json=SAM | {"email": "new@example.com"})
    confirmation = code_in(mailbox.emails[0])
    assert_error(reset(confirmation), 400, "invalid_token")
    forget()
    code = code_in(mailbox.emails[1])
    response = client.post(f"{URL}/verify-email", json={"token": code})
    assert_error(response, 400, "invalid_token")

    # Neither attempt used the code up.
    assert client.post(f"{URL}/verify-email", json={"token": confirmation}).status_code == 200
    assert reset(code).status_code == 200


def test_the_code_is_stored_only_as_a_hash(sam, forget, mailbox, engine):
    forget()
    with engine.connect() as db:
        rows = db.execute(text("SELECT * FROM email_tokens WHERE used_at IS NULL")).all()
    assert len(rows) == 1
    assert code_in(mailbox.emails[0]) not in str(rows)


@pytest.mark.parametrize("password", ["elevenchars", "x" * 129])
def test_a_refused_password_does_not_use_up_the_code(sam, forget, reset, mailbox, password):
    forget()
    code = code_in(mailbox.emails[0])
    refused = reset(code, password)
    assert_error(refused, 422, "invalid_request")
    assert password not in refused.text
    assert reset(code).status_code == 200


# Privacy


def test_asking_does_not_reveal_whether_an_address_has_an_account(sam, client, forget, mailbox):
    client.post(f"{URL}/signup", json=SAM | {"email": "unconfirmed@example.com"})
    mailbox.emails.clear()
    addresses = [SAM["email"], "unconfirmed@example.com", "nobody@example.com"]
    responses = [forget(address) for address in addresses]
    assert len({(response.status_code, response.text) for response in responses}) == 1
    assert [email.to for email in mailbox.emails] == addresses[:2]


def test_an_unconfirmed_account_gets_no_code(client, forget, mailbox, try_login):
    """The password may be a stranger's, so no email may make it work."""
    client.post(f"{URL}/signup", json=SAM | {"password": "the stranger's password"})
    forget()
    assert "sign up again" in mailbox.emails[1].body
    with pytest.raises(AttributeError):
        code_in(mailbox.emails[1])

    client.post(f"{URL}/signup", json=SAM)
    client.post(f"{URL}/verify-email", json={"token": code_in(mailbox.emails[2])})
    assert try_login(OLD).status_code == 200


def test_reset_emails_share_the_limit_of_three_per_address(sam, client, forget, mailbox):
    assert forget().status_code == 202
    body = {"email": SAM["email"]}
    assert client.post(f"{URL}/resend-verification", json=body).status_code == 202
    assert_error(forget(), 429, "rate_limited")
    assert len(mailbox.emails) == 1
    # The limit works the same way without an account.
    results = [forget("nobody@example.com").status_code for _ in range(4)]
    assert results == [202, 202, 202, 429]


# Overlapping requests


def test_a_login_cannot_slip_through_during_a_reset(
    sam, device, forget, reset, mailbox, monkeypatch
):
    """Finish a reset while a login with the old password is still being checked."""
    forget()
    code = code_in(mailbox.emails[0])
    real = passwords.verify_password

    def reset_meanwhile(password_hash, password):
        result = real(password_hash, password)
        assert reset(code).status_code == 200
        return result

    monkeypatch.setattr("app.services.sessions.verify_password", reset_meanwhile)
    assert_error(device().post(f"{URL}/login", json=OLD), 401, "invalid_credentials")


def test_logs_have_no_private_data(sam, forget, reset, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    forget()
    code = code_in(mailbox.emails[0])
    reset(code, "short-pw")
    reset(code)
    reset(code)
    forget("nobody@example.com")
    assert "email_sent" in caplog.text
    for private in ("sam@", "nobody@", SAM["password"], NEW_PASSWORD, "short-pw", code):
        assert private not in caplog.text
