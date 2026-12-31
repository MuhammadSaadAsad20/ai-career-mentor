"""The whole interview workflow through the API, with a fake LLM and a temporary database."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import assessment

URL = "/api/v1/interviews"
NEW = {"role": "Backend Engineer", "experience": 3}


@pytest.fixture
def client(candidate):
    return candidate()


@pytest.fixture
def interview(client):
    response = client.post(URL, json=NEW)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def answer(client, interview):
    """Answer question 1 to 5."""

    def submit(number, answer_text="My answer"):
        question_id = interview["questions"][number - 1]["id"]
        return client.post(
            f"{URL}/{interview['id']}/questions/{question_id}/answer",
            json={"answer_text": answer_text},
        )

    return submit


@pytest.fixture
def retry(client, interview):
    def send(number):
        question_id = interview["questions"][number - 1]["id"]
        return client.post(f"{URL}/{interview['id']}/questions/{question_id}/evaluation")

    return send


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def statuses(body):
    return [question["status"] for question in body["questions"]]


# Creating


def test_new_interview_is_in_progress_without_a_score(interview, client):
    assert interview["status"] == "in_progress"
    assert interview["overall_score"] is None
    assert interview["candidate_name"] == "Sam"
    assert (interview["level"], interview["difficulty"]) == ("Intermediate", "Medium")
    assert interview["created_at"] == "2026-01-15T12:00:00Z"  # The fake clock's time.
    assert [q["question_number"] for q in interview["questions"]] == [1, 2, 3, 4, 5]
    assert statuses(interview) == ["unanswered"] * 5
    assert client.get(f"{URL}/{interview['id']}").json() == interview


def test_candidate_can_override_the_difficulty(client, llm):
    body = client.post(URL, json=NEW | {"difficulty": "Hard"}).json()
    assert (body["level"], body["difficulty"]) == ("Intermediate", "Hard")
    assert llm.calls[0][1]["difficulty"] == "Hard"


@pytest.mark.parametrize("change", [
    {"candidate_name": "Eve"},  # Comes from the account.
    {"dificulty": "Hard"},
    {"role": "   "},
    {"role": "\t\n"},
    {"role": "x" * 101},
    {"role": "null\x00character"},
    {"experience": 51},
    {"experience": -1},
    {"difficulty": "Impossible"},
])
def test_invalid_requests_are_rejected_before_any_llm_call(client, llm, change):
    assert_error(client.post(URL, json=NEW | change), 422, "invalid_request")
    assert llm.calls == []


@pytest.mark.parametrize("questions", [[], ["Only one?"], ["Q?"] * 4 + ["  "], ["Q?"] * 6])
def test_nothing_is_saved_without_a_full_set_of_questions(client, llm, questions):
    llm.questions = questions
    assert_error(client.post(URL, json=NEW), 502, "llm_unavailable")
    assert client.get(URL).json()["total"] == 0


def test_nothing_is_saved_when_generation_fails(client, llm):
    llm.fail = True
    assert_error(client.post(URL, json=NEW), 502, "llm_unavailable")
    assert client.get(URL).json()["total"] == 0


# Listing and viewing


def test_list_is_paginated_newest_first(client):
    ids = [client.post(URL, json=NEW).json()["id"] for _ in range(3)]
    page = client.get(URL, params={"limit": 2, "offset": 1}).json()
    assert [item["id"] for item in page["items"]] == [ids[1], ids[0]]
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
    assert_error(client.get(URL, params={"limit": 101}), 422, "invalid_request")


def test_errors_share_one_shape(client):
    assert_error(client.get(f"{URL}/999"), 404, "not_found")
    assert_error(client.get(f"{URL}/abc"), 422, "invalid_request")
    assert_error(client.get(f"{URL}/{2**31 - 1}"), 404, "not_found")
    assert_error(client.get(f"{URL}/{2**31}"), 422, "invalid_request")
    assert_error(client.get("/api/v1/nowhere"), 404, "http_error")
    assert_error(client.delete(URL), 405, "http_error")


# Answering


def test_feedback_comes_back_with_each_answer(answer, llm):
    response = answer(1, "  Lists are mutable.  ")
    assert response.status_code == 201
    body = response.json()
    assert statuses(body) == ["evaluated"] + ["unanswered"] * 4
    saved = body["questions"][0]["answer"]
    assert saved["answer_text"] == "Lists are mutable."
    assert saved["evaluation"]["score"] == 7.3
    assert saved["evaluation"]["strengths"] == ["clear"]
    assert body["status"] == "in_progress"
    assert body["overall_score"] is None
    assert llm.calls[-1] == (
        "evaluate_answer",
        {"role": "Backend Engineer", "question": "Question 1?", "answer": "Lists are mutable."},
    )


def test_answering_every_question_completes_the_interview(answer, llm):
    for number in range(1, 5):
        assert answer(number).json()["status"] == "in_progress"
    llm.assessment = assessment(
        technical_correctness=0, completeness=0, relevance=0, depth=0, clarity=0
    )
    body = answer(5).json()
    assert body["status"] == "completed"
    assert body["overall_score"] == 5.84  # (4 * 7.3 + 0) / 5


def test_answers_are_final(answer, client, interview):
    answer(1, "First")
    assert_error(answer(1, "Second"), 409, "conflict")
    body = client.get(f"{URL}/{interview['id']}").json()
    assert body["questions"][0]["answer"]["answer_text"] == "First"


@pytest.mark.parametrize("answer_text", ["", "   ", "x" * 10_001, "xxx\x00"])
def test_invalid_answers_are_rejected_without_echoing_them(answer, llm, answer_text):
    calls = len(llm.calls)
    response = answer(1, answer_text)
    assert_error(response, 422, "invalid_request")
    assert "xxx" not in response.text
    assert len(llm.calls) == calls


def test_a_question_must_belong_to_the_interview(client, interview):
    other = client.post(URL, json=NEW).json()
    url = f"{URL}/{other['id']}/questions/{interview['questions'][0]['id']}/answer"
    assert_error(client.post(url, json={"answer_text": "Hi"}), 404, "not_found")


# Pending evaluations


def test_a_failed_evaluation_keeps_the_answer_and_can_be_retried(answer, retry, llm):
    llm.fail = True
    response = answer(1, "Do not lose me")
    assert response.status_code == 201
    assert statuses(response.json())[0] == "pending_evaluation"
    assert response.json()["questions"][0]["answer"]["answer_text"] == "Do not lose me"

    assert_error(retry(1), 502, "llm_unavailable")

    llm.fail = False
    assert statuses(retry(1).json())[0] == "evaluated"
    assert_error(retry(1), 409, "conflict")


def test_an_unexpected_error_still_keeps_the_answer(answer, client, interview, llm):
    def crash():
        raise RuntimeError("bug")

    llm.during_call = crash
    assert_error(answer(1), 500, "internal_error")
    assert statuses(client.get(f"{URL}/{interview['id']}").json())[0] == "pending_evaluation"


def test_an_unanswered_question_cannot_be_evaluated(retry):
    assert_error(retry(1), 409, "conflict")


def test_a_pending_answer_holds_back_completion(answer, retry, llm):
    llm.fail = True
    answer(1)
    llm.fail = False
    for number in range(2, 6):
        assert answer(number).json()["status"] == "in_progress"
    body = retry(1).json()
    assert (body["status"], body["overall_score"]) == ("completed", 7.3)


# Ending early and cancelling


def test_ending_early_scores_only_the_evaluated_questions(answer, client, interview):
    answer(1)
    answer(3)
    body = client.post(f"{URL}/{interview['id']}/end").json()
    assert statuses(body) == ["evaluated", "skipped", "evaluated", "skipped", "skipped"]
    assert (body["status"], body["overall_score"]) == ("completed", 7.3)


def test_ending_early_with_no_answers_cancels(client, interview):
    body = client.post(f"{URL}/{interview['id']}/end").json()
    assert (body["status"], body["overall_score"]) == ("cancelled", None)


def test_ending_early_waits_for_a_pending_evaluation(answer, retry, client, interview, llm):
    llm.fail = True
    answer(1)
    body = client.post(f"{URL}/{interview['id']}/end").json()
    assert (body["status"], body["overall_score"]) == ("in_progress", None)
    assert_error(answer(2), 409, "conflict")

    llm.fail = False
    body = retry(1).json()
    assert (body["status"], body["overall_score"]) == ("completed", 7.3)


@pytest.mark.parametrize("finish", ["end", "cancel"])
def test_a_finished_interview_cannot_change(answer, retry, client, interview, finish):
    answer(1)
    before = client.post(f"{URL}/{interview['id']}/{finish}").json()
    for response in (
        answer(2),
        retry(1),
        client.post(f"{URL}/{interview['id']}/end"),
        client.post(f"{URL}/{interview['id']}/cancel"),
    ):
        assert_error(response, 409, "conflict")
    assert client.get(f"{URL}/{interview['id']}").json() == before


def test_null_characters_from_the_llm_do_not_lose_the_evaluation(answer, llm):
    llm.assessment = assessment(better_answer="A\x00B", strengths=["C\x00D"])
    evaluation = answer(1).json()["questions"][0]["answer"]["evaluation"]
    assert (evaluation["better_answer"], evaluation["strengths"]) == ("AB", ["CD"])


# Requests that overlap


def test_simultaneous_answers_to_one_question_save_only_one(answer):
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda n: answer(1, f"Answer {n}"), range(8)))
    assert sorted(response.status_code for response in responses) == [201] + [409] * 7


def test_simultaneous_last_answers_complete_the_interview(answer, client, interview):
    with ThreadPoolExecutor(5) as pool:
        responses = list(pool.map(answer, range(1, 6)))
    assert [response.status_code for response in responses] == [201] * 5
    body = client.get(f"{URL}/{interview['id']}").json()
    assert (body["status"], body["overall_score"]) == ("completed", 7.3)


def test_no_transaction_is_open_while_the_llm_works(client, llm, engine):
    """An open one would hold a connection, and perhaps a lock, for the whole LLM call."""
    open_transactions = []

    def look():
        with engine.connect() as db:
            open_transactions.append(db.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                "AND pid <> pg_backend_pid() AND state <> 'idle'"
            )).scalar())

    llm.during_call = look
    interview = client.post(URL, json=NEW).json()
    question = f"{URL}/{interview['id']}/questions/{interview['questions'][0]['id']}"
    llm.fail = True
    client.post(f"{question}/answer", json={"answer_text": "Hi"})
    client.post(f"{question}/evaluation")
    assert open_transactions == [0, 0, 0]


def test_cancelling_during_an_evaluation_wins(answer, client, interview, llm):
    for number in range(1, 5):
        answer(number)
    llm.during_call = lambda: client.post(f"{URL}/{interview['id']}/cancel")
    body = answer(5).json()  # Would complete the interview if the cancellation were missed.
    assert (body["status"], body["overall_score"]) == ("cancelled", None)


def test_ending_during_an_evaluation_completes_when_it_finishes(answer, client, interview, llm):
    llm.during_call = lambda: client.post(f"{URL}/{interview['id']}/end")
    body = answer(1).json()
    assert (body["status"], body["overall_score"]) == ("completed", 7.3)


def test_a_retry_during_an_evaluation_is_refused(answer, retry, llm):
    llm.during_call = lambda: assert_error(retry(1), 409, "conflict")
    assert statuses(answer(1).json())[0] == "evaluated"
    assert [name for name, _ in llm.calls] == ["generate_questions", "evaluate_answer"]


def test_a_very_late_evaluation_does_not_replace_a_newer_one(answer, retry, llm, clock):
    """After ten minutes a call counts as lost. If it still finishes, only one result is saved."""

    def retry_meanwhile():
        llm.during_call = lambda: None
        clock.advance(minutes=10)
        llm.assessment = assessment(strengths=["from the retry"])
        assert retry(1).status_code == 200
        llm.assessment = assessment(strengths=["too late"])

    llm.during_call = retry_meanwhile
    body = answer(1).json()
    assert body["questions"][0]["answer"]["evaluation"]["strengths"] == ["from the retry"]


# The database's own rules


def test_foreign_keys_are_enforced(engine):
    with pytest.raises(IntegrityError) as error, engine.begin() as db:
        db.execute(
            text("INSERT INTO answers (question_id, answer_text) VALUES (999, :t)"),
            {"t": "private"},
        )
    assert "private" not in str(error.value)  # Error messages end up in logs.
