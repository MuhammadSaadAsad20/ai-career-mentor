"""Signing up and confirming an address through the API, with a fake mailbox."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from argon2 import PasswordHasher
from sqlalchemy import text

URL = "/api/v1/auth"
SAM = {"name": "Sam", "email": "sam@example.com", "password": "correct horse battery"}


@pytest.fixture
def sign_up(client):
    return lambda **changes: client.post(f"{URL}/signup", json=SAM | changes)


@pytest.fixture
def confirm(client):
    return lambda token: client.post(f"{URL}/verify-email", json={"token": token})


@pytest.fixture
def resend(client):
    return lambda email=SAM["email"]: client.post(
        f"{URL}/resend-verification", json={"email": email}
    )


@pytest.fixture
def accounts(engine):
    """Read accounts directly, because no endpoint shows them yet."""

    def read():
        with engine.connect() as db:
            return db.execute(text("SELECT * FROM accounts ORDER BY id")).all()

    return read


def code_in(email) -> str:
    return re.search(r"^\S{40,}$", email.body, re.MULTILINE).group()


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    assert response.json()["error"]["code"] == code


# Signing up


def test_signing_up_and_confirming(sign_up, confirm, mailbox, accounts, clock):
    assert sign_up().status_code == 202
    [account] = accounts()
    assert (account.name, account.email, account.confirmed_at) == ("Sam", "sam@example.com", None)
    [email] = mailbox.emails
    assert email.to == "sam@example.com"

    clock.advance(hours=1)
    assert confirm(code_in(email)).status_code == 200
    assert accounts()[0].confirmed_at == clock.now


def test_the_password_is_stored_only_as_an_argon2id_hash(sign_up, accounts):
    sign_up()
    stored = accounts()[0].password_hash
    assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert PasswordHasher().verify(stored, SAM["password"])


@pytest.mark.parametrize("password", ["x" * 12, "x" * 128, "  spaces count  ", "pässwörd-ünïcode"])
def test_any_password_of_the_right_length_is_accepted(sign_up, password):
    assert sign_up(password=password).status_code == 202


@pytest.mark.parametrize("password", ["", "x" * 11, "x" * 129])
def test_other_passwords_get_a_clear_message(sign_up, mailbox, password):
    response = sign_up(password=password)
    assert_error(response, 422, "invalid_request")
    assert response.json()["error"]["details"] == [
        {"field": ["body", "password"], "message": "Password must be 12 to 128 characters long"}
    ]
    assert mailbox.emails == []


@pytest.mark.parametrize("change", [
    {"email": "not an address"},
    {"email": "sam@example.com\nBcc: everyone@example.com"},
    {"email": "İsam@example.com"},
    {"name": "  "},
])
def test_invalid_details_are_rejected(sign_up, mailbox, change):
    assert_error(sign_up(**change), 422, "invalid_request")
    assert mailbox.emails == []


def test_the_name_is_not_in_the_email(sign_up, mailbox):
    """Otherwise anybody could use our emails to send a stranger an advert."""
    sign_up(name="Win at evil.example")
    assert "evil" not in mailbox.emails[0].subject + mailbox.emails[0].body


# One address, one account


def test_capital_letters_in_an_address_do_not_matter(sign_up, confirm, mailbox, accounts):
    sign_up(email="Sam@Example.COM")
    confirm(code_in(mailbox.emails[0]))
    sign_up(email="SAM@example.com")
    assert [account.email for account in accounts()] == ["sam@example.com"]
    assert mailbox.emails[1].subject == "You already have an account"


def test_an_existing_account_is_revealed_only_by_email(
    sign_up, confirm, resend, mailbox, accounts
):
    first = sign_up()
    confirm(code_in(mailbox.emails[0]))
    before = accounts()

    again = sign_up(name="Eve", password="a different password")
    assert (again.status_code, again.json()) == (first.status_code, first.json())
    assert accounts() == before
    assert "log in" in mailbox.emails[1].body
    assert not re.search(r"^\S{40,}$", mailbox.emails[1].body, re.MULTILINE)

    known, unknown = resend(), resend("nobody@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(mailbox.emails) == 2


def test_signing_up_again_replaces_an_unconfirmed_account(
    sign_up, confirm, mailbox, accounts, clock
):
    """A stranger who registers somebody's address must not keep a password that works."""
    sign_up(name="Eve", password="the stranger's password")
    clock.advance(days=3)
    sign_up()

    [account] = accounts()
    assert (account.name, account.created_at) == ("Sam", clock.now)
    assert PasswordHasher().verify(account.password_hash, SAM["password"])
    assert_error(confirm(code_in(mailbox.emails[0])), 400, "invalid_token")
    assert confirm(code_in(mailbox.emails[1])).status_code == 200


def test_simultaneous_sign_ups_create_one_account(sign_up, confirm, mailbox, accounts):
    with ThreadPoolExecutor(3) as pool:
        responses = list(pool.map(lambda _: sign_up(), range(3)))
    assert [response.status_code for response in responses] == [202] * 3
    assert len(accounts()) == 1
    results = [confirm(code_in(email)).status_code for email in mailbox.emails]
    assert sorted(results) == [200, 400, 400]


# Codes


def test_a_code_works_once(sign_up, confirm, mailbox):
    sign_up()
    code = code_in(mailbox.emails[0])
    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(lambda _: confirm(code).status_code, range(5)))
    assert sorted(results) == [200, 400, 400, 400, 400]


def test_a_code_expires_after_24_hours(sign_up, confirm, resend, mailbox, clock):
    sign_up()
    clock.advance(hours=23, minutes=59)
    resend()
    first, second = map(code_in, mailbox.emails)
    clock.advance(hours=24)
    expired = confirm(second)
    assert_error(expired, 400, "invalid_token")
    # Expired, replaced and invented codes cannot be told apart.
    assert expired.json() == confirm(first).json() == confirm("invented").json()


def test_a_code_still_works_just_before_it_expires(sign_up, confirm, mailbox, clock):
    sign_up()
    clock.advance(hours=23, minutes=59)
    assert confirm(code_in(mailbox.emails[0])).status_code == 200


def test_a_newer_code_cancels_the_older_one(sign_up, confirm, resend, mailbox):
    sign_up()
    assert resend().status_code == 202
    old, new = map(code_in, mailbox.emails)
    assert_error(confirm(old), 400, "invalid_token")
    assert confirm(new).status_code == 200


def test_opening_a_link_cannot_use_a_code(sign_up, client, mailbox, accounts):
    sign_up()
    code = code_in(mailbox.emails[0])
    assert client.get(f"{URL}/verify-email", params={"token": code}).status_code == 405
    assert accounts()[0].confirmed_at is None


def test_the_code_is_stored_only_as_a_hash(sign_up, mailbox, engine):
    sign_up()
    with engine.connect() as db:
        [row] = db.execute(text("SELECT * FROM email_tokens")).all()
    assert code_in(mailbox.emails[0]) not in str(row)


# Limits and failures


def test_three_emails_per_address_per_hour(sign_up, resend, mailbox, clock):
    sign_up()
    clock.advance(minutes=20)
    resend("SAM@example.com")
    resend()
    refused = resend()
    assert_error(refused, 429, "rate_limited")
    assert refused.json()["error"]["retry_at"] == "2026-01-15T13:00:00Z"
    assert_error(sign_up(), 429, "rate_limited")
    assert sign_up(email="other@example.com").status_code == 202
    assert len(mailbox.emails) == 4

    clock.advance(minutes=40)
    assert resend().status_code == 202
    assert_error(resend(), 429, "rate_limited")


def test_simultaneous_requests_cannot_pass_the_limit(resend):
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda _: resend("nobody@example.com").status_code, range(12)))
    assert sorted(results) == [202] * 3 + [429] * 9


def test_the_limit_does_not_reveal_whether_an_account_exists(resend):
    assert [resend("nobody@example.com").status_code for _ in range(4)] == [202, 202, 202, 429]


def test_a_failed_email_keeps_the_account(sign_up, confirm, resend, mailbox, accounts):
    mailbox.fail = True
    assert sign_up().status_code == 202
    assert len(accounts()) == 1

    mailbox.fail = False
    resend()
    assert confirm(code_in(mailbox.emails[0])).status_code == 200


def test_logs_have_no_private_data(sign_up, confirm, resend, mailbox, caplog):
    caplog.set_level(logging.DEBUG)
    sign_up()
    code = code_in(mailbox.emails[0])
    confirm(code)
    confirm(code)
    mailbox.fail = True
    sign_up()
    sign_up(password="short-pw")
    resend("nobody@example.com")
    assert "email_sent" in caplog.text
    assert "email_failed error=ConnectionRefusedError" in caplog.text
    for private in ("sam@", "nobody@", SAM["password"], "short-pw", code):
        assert private not in caplog.text


# Other websites


@pytest.mark.parametrize("origin", [
    "https://evil.example", "null", "http://testserver.evil.example", "http://testserver:81",
])
def test_changes_from_other_websites_are_refused(client, mailbox, origin):
    headers = {"origin": origin}
    response = client.post(f"{URL}/signup", json=SAM, headers=headers)
    assert_error(response, 403, "cross_origin")
    assert mailbox.emails == []
    interview = {"candidate_name": "Sam", "role": "Engineer", "experience": 1}
    response = client.post("/api/v1/interviews", json=interview, headers=headers)
    assert_error(response, 403, "cross_origin")


def test_changes_from_our_own_website_are_allowed(client):
    headers = {"origin": "http://testserver"}
    assert client.post(f"{URL}/signup", json=SAM, headers=headers).status_code == 202


def test_every_change_goes_through_the_origin_check(client):
    for path, operations in client.get("/openapi.json").json()["paths"].items():
        for method in operations.keys() - {"get"}:
            url = path.replace("{interview_id}", "1").replace("{question_id}", "1")
            response = client.request(method, url, headers={"origin": "https://evil.example"})
            assert response.status_code == 403, f"{method} {path}"
