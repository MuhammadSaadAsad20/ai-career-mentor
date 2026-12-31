"""Three new interviews per day, and five evaluation attempts per answer and day."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from tests.test_accounts import assert_error

URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


def create(browser):
    return browser.post(URL, json=NEW)


# Interviews per day


def test_the_fourth_interview_of_a_day_is_refused(sam, candidate, llm):
    assert [create(sam).status_code for _ in range(3)] == [201] * 3
    calls = len(llm.calls)
    refused = create(sam)
    assert_error(refused, 429, "daily_limit_reached")
    assert refused.json()["error"]["retry_at"] == "2026-01-16T00:00:00Z"
    assert len(llm.calls) == calls
    # Every account has its own limit.
    assert create(candidate("Eve")).status_code == 201


def test_the_limit_resets_at_midnight_in_utc(candidate, clock):
    clock.now = datetime(2026, 1, 15, 23, 59, 59, tzinfo=timezone.utc)
    sam = candidate("Sam")
    for _ in range(3):
        create(sam)
    assert_error(create(sam), 429, "daily_limit_reached")
    clock.advance(seconds=1)
    assert [create(sam).status_code for _ in range(4)] == [201] * 3 + [429]


def test_simultaneous_requests_cannot_pass_the_limit(sam, llm):
    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(lambda _: create(sam).status_code, range(10)))
    assert sorted(results) == [201] * 3 + [429] * 7
    assert len(llm.calls) == 3
    assert sam.get(URL).json()["total"] == 3


def test_a_place_is_taken_before_the_llm_is_called(sam, llm):
    create(sam)
    create(sam)
    during = []

    def create_another():
        llm.during_call = lambda: None
        during.append(create(sam).status_code)

    llm.during_call = create_another
    assert create(sam).status_code == 201
    assert during == [429]


def test_a_failed_creation_gives_its_place_back(sam, llm):
    llm.fail = True
    for _ in range(4):
        assert_error(create(sam), 502, "llm_unavailable")
    llm.fail = False
    llm.questions, good = ["Only one?"], llm.questions
    assert_error(create(sam), 502, "llm_unavailable")
    llm.questions = good
    assert [create(sam).status_code for _ in range(4)] == [201] * 3 + [429]


def test_a_place_left_by_a_crash_is_free_after_ten_minutes(sam, engine, clock):
    for _ in range(3):
        create(sam)
    with engine.begin() as db:  # As if the app had stopped during the last call.
        db.execute(text("UPDATE llm_usage SET state = 'reserved' WHERE id = 3"))
    clock.advance(minutes=9, seconds=59)
    assert_error(create(sam), 429, "daily_limit_reached")
    clock.advance(seconds=1)
    assert create(sam).status_code == 201


def test_cancelled_and_deleted_interviews_still_count(sam):
    first, second, _ = (create(sam).json()["id"] for _ in range(3))
    sam.post(f"{URL}/{first}/cancel")
    sam.delete(f"{URL}/{second}")
    assert_error(create(sam), 429, "daily_limit_reached")


# Evaluations per answer


@pytest.fixture
def pending(sam, llm):
    """An answer whose first evaluation failed. Returns a function that retries it."""
    interview = create(sam).json()
    path = f"{URL}/{interview['id']}/questions/{interview['questions'][0]['id']}"
    llm.fail = True
    sam.post(f"{path}/answer", json={"answer_text": "Keep me"})
    llm.calls.clear()

    def retry():
        return sam.post(f"{path}/evaluation")

    retry.interview_id = interview["id"]
    return retry


def test_five_attempts_per_day_including_the_first(sam, llm, pending, clock):
    for _ in range(4):
        assert_error(pending(), 502, "llm_unavailable")
    refused = pending()
    assert_error(refused, 429, "evaluation_limit_reached")
    assert refused.json()["error"]["retry_at"] == "2026-01-16T00:00:00Z"
    assert len(llm.calls) == 4

    # The answer is safe, and other answers have their own limit.
    interview = sam.get(f"{URL}/{pending.interview_id}").json()
    assert interview["questions"][0]["answer"]["answer_text"] == "Keep me"
    llm.fail = False
    other = f"{URL}/{interview['id']}/questions/{interview['questions'][1]['id']}/answer"
    body = sam.post(other, json={"answer_text": "Hi"}).json()
    assert body["questions"][1]["status"] == "evaluated"

    clock.advance(hours=12)
    assert pending().json()["questions"][0]["status"] == "evaluated"


def test_simultaneous_retries_make_one_call(llm, pending):
    llm.fail = False
    others = []

    def retry_meanwhile():
        with ThreadPoolExecutor(5) as pool:
            others.extend(pool.map(lambda _: pending(), range(5)))

    llm.during_call = retry_meanwhile
    assert pending().json()["questions"][0]["status"] == "evaluated"
    for response in others:
        assert_error(response, 409, "conflict")
    assert "being evaluated right now" in others[0].json()["error"]["message"]
    assert len(llm.calls) == 1


def test_retries_that_start_together_make_one_call(llm, pending):
    llm.fail = False
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: pending().status_code, range(8)))
    assert sorted(results) == [200] + [409] * 7
    assert len(llm.calls) == 1


def test_a_crash_does_not_block_retries_for_good(llm, pending, engine, clock):
    with engine.begin() as db:
        db.execute(text("UPDATE llm_usage SET state = 'reserved' WHERE answer_id IS NOT NULL"))
    llm.fail = False
    assert_error(pending(), 409, "conflict")
    clock.advance(minutes=10)
    assert pending().json()["questions"][0]["status"] == "evaluated"
