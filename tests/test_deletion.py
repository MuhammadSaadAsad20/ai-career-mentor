"""Deleting an interview for good, through the API."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from tests.test_accounts import assert_error

URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}
TABLES = ("interviews", "questions", "answers", "evaluations")


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


@pytest.fixture
def create(sam):
    return lambda: sam.post(URL, json=NEW).json()


@pytest.fixture
def counts(engine):
    """How many rows each table has. Deleted data must be gone, not merely hidden by the API."""

    def read():
        with engine.connect() as db:
            return [db.execute(text(f"SELECT count(*) FROM {table}")).scalar() for table in TABLES]

    return read


def path(interview, question=None, action="answer"):
    url = f"{URL}/{interview['id']}"
    return url if question is None else f"{url}/questions/{question['id']}/{action}"


def answer(browser, interview, number=1):
    question = interview["questions"][number - 1]
    return browser.post(path(interview, question), json={"answer_text": "My answer"})


def leave_in_progress(sam, interview, llm):
    answer(sam, interview)


def complete(sam, interview, llm):
    for number in range(1, 6):
        answer(sam, interview, number)


def cancel(sam, interview, llm):
    answer(sam, interview)
    sam.post(f"{path(interview)}/cancel")


def leave_pending(sam, interview, llm):
    llm.fail = True
    answer(sam, interview)
    llm.fail = False


@pytest.mark.parametrize("prepare,status", [
    (leave_in_progress, "in_progress"),
    (complete, "completed"),
    (cancel, "cancelled"),
    (leave_pending, "in_progress"),
])
def test_deleting_removes_everything_in_the_interview(sam, create, counts, llm, prepare, status):
    kept = create()
    answer(sam, kept)
    kept = sam.get(path(kept)).json()
    before = counts()
    interview = create()
    prepare(sam, interview, llm)
    assert sam.get(path(interview)).json()["status"] == status

    response = sam.delete(path(interview))
    assert (response.status_code, response.content) == (204, b"")

    assert counts() == before == [1, 5, 1, 1]
    assert_error(sam.get(path(interview)), 404, "not_found")
    page = sam.get(URL).json()
    assert ([item["id"] for item in page["items"]], page["total"]) == ([kept["id"]], 1)
    assert sam.get(path(kept)).json() == kept


def test_deleting_twice_finds_nothing(sam, create):
    interview = create()
    assert sam.delete(path(interview)).status_code == 204
    assert_error(sam.delete(path(interview)), 404, "not_found")


def test_somebody_else_cannot_delete_it(sam, candidate, create, counts):
    interview = create()
    assert_error(candidate("Eve").delete(path(interview)), 404, "not_found")
    assert counts() == [1, 5, 0, 0]
    assert sam.get(path(interview)).json() == interview


# Overlapping requests


@pytest.mark.parametrize("llm_fails", [False, True])
def test_a_result_that_arrives_after_deletion_is_discarded(sam, create, counts, llm, llm_fails):
    interview = create()
    deleted = []

    def delete_meanwhile():
        deleted.append(sam.delete(path(interview)).status_code)
        llm.fail = llm_fails

    llm.during_call = delete_meanwhile
    assert_error(answer(sam, interview), 404, "not_found")
    assert deleted == [204]
    assert counts() == [0, 0, 0, 0]


def test_a_retry_that_finishes_after_deletion_is_discarded(sam, create, counts, llm):
    interview = create()
    leave_pending(sam, interview, llm)
    llm.during_call = lambda: sam.delete(path(interview))
    response = sam.post(path(interview, interview["questions"][0], "evaluation"))
    assert_error(response, 404, "not_found")
    assert counts() == [0, 0, 0, 0]


def test_simultaneous_deletions_delete_once(sam, create, counts):
    interview = create()
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: sam.delete(path(interview)).status_code, range(6)))
    assert sorted(results) == [204] + [404] * 5
    assert counts() == [0, 0, 0, 0]


def test_answers_that_arrive_during_deletion_leave_nothing_behind(sam, create, counts, clock):
    """Without a lock, the answer could be added to a question that is being deleted."""
    for _ in range(5):
        clock.advance(days=1)  # Because of the daily limit.
        interview = create()
        with ThreadPoolExecutor(6) as pool:
            answers = [pool.submit(answer, sam, interview, number) for number in range(1, 6)]
            deletion = pool.submit(sam.delete, path(interview))
        assert deletion.result().status_code == 204
        assert {response.result().status_code for response in answers} <= {201, 404}
        assert counts() == [0, 0, 0, 0]
