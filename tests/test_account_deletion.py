"""Deleting an account with everything in it, through the API."""

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.models import Base
from tests.conftest import code_in, log_in
from tests.test_accounts import SAM, assert_error
from tests.test_accounts import URL as AUTH

ACCOUNT = "/api/v1/account"
URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}
DETAILS = {"email": SAM["email"], "password": SAM["password"]}


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


@pytest.fixture
def counts(engine):
    def read():
        with engine.connect() as db:
            return {
                table.name: db.execute(text(f"SELECT count(*) FROM {table.name}")).scalar()
                for table in Base.metadata.sorted_tables
            }

    return read


@pytest.fixture
def usage(engine):
    def read():
        with engine.connect() as db:
            query = "SELECT account_id, answer_id, state, cost_usd FROM llm_usage ORDER BY id"
            return db.execute(text(query)).all()

    return read


def delete_account(browser, password=SAM["password"]):
    return browser.request("DELETE", ACCOUNT, json={"password": password})


def start(browser):
    """Create an interview and return the path for answering its first question."""
    interview = browser.post(URL, json=NEW).json()
    return f"{URL}/{interview['id']}/questions/{interview['questions'][0]['id']}/answer"


def test_everything_in_the_account_is_deleted(sam, device, client, candidate, counts):
    eve = candidate("Eve")
    eve.post(start(eve), json={"answer_text": "Eve's"})
    client.post(f"{AUTH}/forgot-password", json={"email": "eve@example.com"})
    before = counts()

    phone = device()
    log_in(phone, DETAILS)
    sam.post(start(sam), json={"answer_text": "Sam's"})
    start(sam)
    client.post(f"{AUTH}/forgot-password", json={"email": SAM["email"]})

    response = delete_account(sam)
    assert (response.status_code, response.content) == (204, b"")
    assert "__Host-session" not in sam.cookies
    assert_error(phone.get(ACCOUNT), 401, "not_logged_in")
    assert_error(client.post(f"{AUTH}/login", json=DETAILS), 401, "invalid_credentials")

    after = counts()
    # Spending stays, and so do the counts for the email limit, which hold no address.
    for kept in ("llm_usage", "rate_limit_events"):
        assert after.pop(kept) > before.pop(kept)
    # Sam's account and session already existed when Eve's data was counted.
    before["accounts"] -= 1
    before["sessions"] -= 1
    before["email_tokens"] -= 1
    assert after == before
    assert eve.get(URL).json()["total"] == 1


def test_spending_stays_without_a_link_to_the_account(sam, usage):
    sam.post(start(sam), json={"answer_text": "Hi"})
    costs = [row.cost_usd for row in usage()]
    delete_account(sam)
    assert [row.cost_usd for row in usage()] == costs
    assert {(row.account_id, row.answer_id) for row in usage()} == {(None, None)}


def test_the_password_is_required(sam):
    assert_error(delete_account(sam, "wrong password!"), 401, "invalid_credentials")
    assert_error(sam.delete(ACCOUNT), 422, "invalid_request")
    assert sam.get(ACCOUNT).status_code == 200


def test_a_visitor_has_nothing_to_delete(client):
    assert_error(delete_account(client), 401, "not_logged_in")


def test_wrong_passwords_count_towards_the_login_limit(sam, client):
    wrong = DETAILS | {"password": "wrong password!"}
    for _ in range(5):
        assert_error(delete_account(sam, wrong["password"]), 401, "invalid_credentials")
        assert_error(client.post(f"{AUTH}/login", json=wrong), 401, "invalid_credentials")
    assert_error(delete_account(sam), 429, "rate_limited")
    assert_error(client.post(f"{AUTH}/login", json=DETAILS), 429, "rate_limited")
    assert sam.get(ACCOUNT).status_code == 200


def test_the_address_can_sign_up_again(sam, client, mailbox, device):
    start(sam)
    delete_account(sam)
    client.post(f"{AUTH}/signup", json=SAM | {"name": "New Sam"})
    client.post(f"{AUTH}/verify-email", json={"token": code_in(mailbox.emails[-1])})
    browser = device()
    log_in(browser, DETAILS)
    assert browser.get(ACCOUNT).json()["name"] == "New Sam"
    assert browser.get(URL).json()["total"] == 0


def test_an_old_reset_code_does_not_work_on_a_new_account(sam, client, mailbox):
    client.post(f"{AUTH}/forgot-password", json={"email": SAM["email"]})
    code = code_in(mailbox.emails[-1])
    delete_account(sam)
    client.post(f"{AUTH}/signup", json=SAM)
    body = {"token": code, "password": "a brand new password"}
    assert_error(client.post(f"{AUTH}/reset-password", json=body), 400, "invalid_token")


# During an LLM call


@pytest.mark.parametrize("llm_fails", [False, True])
def test_a_late_set_of_questions_is_discarded(sam, llm, counts, usage, llm_fails):
    def delete_meanwhile():
        assert delete_account(sam).status_code == 204
        llm.fail = llm_fails

    llm.during_call = delete_meanwhile
    response = sam.post(URL, json=NEW)
    if llm_fails:
        assert_error(response, 502, "llm_unavailable")
    else:
        assert_error(response, 401, "not_logged_in")
    assert counts()["interviews"] == 0
    assert usage()[0].state == ("failed" if llm_fails else "succeeded")


def test_a_late_evaluation_is_discarded(sam, llm, counts, usage):
    path = start(sam)
    llm.during_call = lambda: delete_account(sam)
    assert_error(sam.post(path, json={"answer_text": "Hi"}), 404, "not_found")
    assert counts()["evaluations"] == counts()["answers"] == 0
    assert usage()[1].state == "succeeded"


def test_requests_that_overlap_a_deletion_cause_no_unexpected_error(candidate, counts, clock):
    """Locks taken in different orders would make PostgreSQL stop one request with a deadlock."""
    for number in range(4):
        browser = candidate(f"Sam{number}")
        paths = [start(browser), start(browser)]
        with ThreadPoolExecutor(6) as pool:
            requests = [
                pool.submit(browser.post, path, json={"answer_text": "Hi"}) for path in paths
            ]
            requests.append(pool.submit(browser.post, URL, json=NEW))
            deletion = pool.submit(delete_account, browser)
            requests += [pool.submit(browser.delete, path.split("/questions")[0]) for path in paths]
        assert deletion.result().status_code == 204
        assert {request.result().status_code for request in requests} <= {201, 204, 401, 404}
        assert counts()["accounts"] == counts()["interviews"] == counts()["questions"] == 0


def test_logs_have_no_private_data(sam, caplog):
    caplog.set_level(logging.DEBUG)
    delete_account(sam, "wrong password!")
    delete_account(sam)
    for private in ("sam@", SAM["password"], "wrong password!"):
        assert private not in caplog.text
