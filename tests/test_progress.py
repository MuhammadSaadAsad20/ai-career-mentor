"""Scores over time, filters, and how many interviews are left today."""

import pytest
from sqlalchemy import text

from tests.conftest import assessment
from tests.test_accounts import assert_error

URL = "/api/v1/interviews"
NEW = {"role": "Backend engineer", "experience": 3}


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


def finish(browser, llm, *answers, role=NEW["role"]):
    """An interview with one answer for each set of category scores, ended early."""
    interview = browser.post(URL, json=NEW | {"role": role}).json()
    for question, scores in zip(interview["questions"], answers):
        llm.assessment = assessment(**scores)
        path = f"{URL}/{interview['id']}/questions/{question['id']}/answer"
        browser.post(path, json={"answer_text": "An answer"})
    return browser.post(f"{URL}/{interview['id']}/end").json()


def test_progress_averages_each_category_per_interview(sam, llm):
    first = finish(sam, llm, {"depth": 2, "clarity": 8}, {"depth": 7, "clarity": 8})
    second = finish(sam, llm, {"depth": 9})
    scored = sam.get(f"{URL}/progress").json()["scored"]
    assert [item["id"] for item in scored] == [first["id"], second["id"]]
    assert (scored[0]["depth"], scored[0]["clarity"], scored[1]["depth"]) == (4.5, 8, 9)
    assert scored[0]["overall_score"] == first["overall_score"]


@pytest.mark.parametrize(
    "change", ["rubric_version = NULL, legacy_score = 7, overall_score = NULL", "rubric_version = 2"]
)
def test_progress_leaves_out_interviews_that_cannot_be_compared(sam, llm, engine, change):
    finish(sam, llm, {})
    with engine.begin() as connection:
        connection.execute(text(f"UPDATE interviews SET {change}"))
    sam.post(URL, json=NEW)  # Still running.
    assert sam.get(f"{URL}/progress").json()["scored"] == []


def test_progress_is_private(sam, candidate, llm):
    finish(sam, llm, {})
    progress = candidate("Eve").get(f"{URL}/progress").json()
    assert (progress["scored"], progress["interviews_left_today"]) == ([], 3)


def test_progress_counts_down_the_daily_limit(sam):
    left = []
    for _ in range(4):
        progress = sam.get(f"{URL}/progress").json()
        left.append(progress["interviews_left_today"])
        sam.post(URL, json=NEW)
    assert left == [3, 2, 1, 0]
    assert progress["new_day_at"] == "2026-01-16T00:00:00Z"


def test_the_list_carries_the_score_of_each_question(sam, llm):
    interview = finish(sam, llm, {}, {})
    expected = [q["answer"] and q["answer"]["evaluation"]["score"] for q in interview["questions"]]
    assert sam.get(URL).json()["items"][0]["question_scores"] == expected
    assert expected[2:] == [None] * 3


def test_the_list_can_be_filtered(sam, llm):
    done = finish(sam, llm, {}, role="Data analyst")
    running = sam.post(URL, json=NEW | {"role": "100% remote engineer"}).json()

    def ids(**params):
        page = sam.get(URL, params=params).json()
        assert page["total"] == len(page["items"])
        return [item["id"] for item in page["items"]]

    assert ids(status="completed") == [done["id"]]
    assert ids(status="in_progress") == [running["id"]]
    assert ids(role="DATA") == [done["id"]]
    assert ids(role="%") == [running["id"]]
    assert ids(role="data", status="in_progress") == []
    assert_error(sam.get(URL, params={"status": "lost"}), 422, "invalid_request")
    assert_error(sam.get(URL, params={"role": "\x00"}), 422, "invalid_request")
