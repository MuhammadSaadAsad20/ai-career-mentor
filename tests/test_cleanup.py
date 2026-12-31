"""The clean-up command: what it removes, and what it must keep."""

import os
import subprocess
import sys

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.cleanup import clean_up
from tests.conftest import code_in, log_in
from tests.databases import ROOT
from tests.test_accounts import SAM, assert_error
from tests.test_accounts import URL as AUTH

ACCOUNT = "/api/v1/account"


@pytest.fixture
def clean(engine, clock):
    def run():
        with Session(engine) as db:
            return list(clean_up(db, clock).values())

    return run


@pytest.fixture
def emails(engine):
    def read():
        with engine.connect() as db:
            return list(db.execute(text("SELECT email FROM accounts ORDER BY email")).scalars())

    return read


def test_only_old_unconfirmed_accounts_are_removed(client, candidate, clean, clock, emails):
    candidate("Confirmed")
    client.post(f"{AUTH}/signup", json=SAM | {"email": "old@example.com"})
    clock.advance(seconds=1)
    client.post(f"{AUTH}/signup", json=SAM | {"email": "new@example.com"})
    clock.advance(days=7, seconds=-1)
    clean()
    assert emails() == ["confirmed@example.com", "new@example.com"]


def test_signing_up_again_restarts_the_seven_days(client, clean, clock, emails, mailbox):
    client.post(f"{AUTH}/signup", json=SAM)
    clock.advance(days=6)
    client.post(f"{AUTH}/signup", json=SAM)
    clock.advance(days=1)
    clean()
    assert emails() == [SAM["email"]]
    confirmation = {"token": code_in(mailbox.emails[-1])}
    assert_error(client.post(f"{AUTH}/verify-email", json=confirmation), 400, "invalid_token")


def test_only_ended_sessions_are_removed(candidate, device, clean, clock):
    sam = candidate("Sam")
    clock.advance(days=1)
    phone = device()
    log_in(phone, {"email": SAM["email"], "password": SAM["password"]})
    clock.advance(days=6)  # Sam's first session was last used seven days ago.
    assert clean()[0] == 1
    assert_error(sam.get(ACCOUNT), 401, "not_logged_in")

    for _ in range(3):
        assert phone.get(ACCOUNT).status_code == 200
        assert clean()[0] == 0
        clock.advance(days=6)
    assert phone.get(ACCOUNT).status_code == 200
    clock.advance(days=6)  # In use all the time, but now 30 days old.
    assert clean()[0] == 1


def test_only_unusable_codes_are_removed(client, candidate, clean, clock, mailbox):
    candidate("Sam")  # Uses a confirmation code.
    client.post(f"{AUTH}/forgot-password", json={"email": SAM["email"]})
    code = code_in(mailbox.emails[-1])
    clock.advance(minutes=59)
    assert clean()[1] == 1
    body = {"token": code, "password": "a brand new password"}
    assert client.post(f"{AUTH}/reset-password", json=body).status_code == 200
    assert clean()[1] == 1  # The code that was just used.

    client.post(f"{AUTH}/forgot-password", json={"email": SAM["email"]})
    clock.advance(hours=1)
    assert clean()[1] == 1


def test_attempts_are_kept_while_they_count(client, candidate, clean, clock):
    candidate("Sam")
    wrong = {"email": SAM["email"], "password": "wrong password!"}
    for _ in range(10):
        client.post(f"{AUTH}/login", json=wrong)
    clean()
    assert_error(client.post(f"{AUTH}/login", json=wrong), 429, "rate_limited")
    clock.advance(days=1)
    assert clean()[3] == 12  # And the sign-up email, for its address and for its network.


def test_running_it_twice_is_safe(client, candidate, clean, clock):
    candidate("Confirmed")
    client.post(f"{AUTH}/signup", json=SAM)
    clock.advance(days=40)
    assert min(clean()) > 0
    assert clean() == [0, 0, 0, 0]


def test_the_command_reports_counts_without_addresses(client, engine):
    client.post(f"{AUTH}/signup", json=SAM)  # The fake clock is many months ago.
    result = subprocess.run(
        [sys.executable, ROOT / "scripts" / "clean_up.py"],
        env=os.environ | {"DATABASE_URL": engine.url.render_as_string(hide_password=False)},
        capture_output=True, text=True, check=True,
    )
    assert "Removed 1 unconfirmed accounts." in result.stdout
    assert "@" not in result.stdout + result.stderr
