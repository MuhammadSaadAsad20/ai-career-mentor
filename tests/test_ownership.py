"""Interviews are private to the Candidate who created them."""

import inspect

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.services import interviews
from tests.conftest import AUTH, log_in
from tests.test_accounts import assert_error

URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}


def interview_endpoints() -> list[tuple[str, str]]:
    """Every method and path that touches interviews, read from the app itself."""
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if "interview" in path
        for method in operations
    ]


ONE_INTERVIEW = [(m, p) for m, p in interview_endpoints() if "{interview_id}" in p]


def call(browser, method, path, interview_id=1, question_id=1):
    url = path.format(interview_id=interview_id, question_id=question_id)
    # The only body that an endpoint for one interview takes. The others ignore it.
    body = {"json": {"answer_text": "Not mine"}} if method == "POST" else {}
    return browser.request(method, url, **body)


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


@pytest.fixture
def eve(candidate):
    return candidate("Eve")


@pytest.fixture
def interview(sam, llm):
    """Sam's interview, with one answer waiting for its evaluation, so that a retry is possible."""
    interview = sam.post(URL, json=NEW).json()
    llm.fail = True
    question = interview["questions"][0]["id"]
    sam.post(f"{URL}/{interview['id']}/questions/{question}/answer", json={"answer_text": "Mine"})
    llm.fail = False
    return sam.get(f"{URL}/{interview['id']}").json()


def test_the_endpoint_list_is_complete():
    """If this fails, a new endpoint without an interview ID needs its own ownership test."""
    others = set(interview_endpoints()) - set(ONE_INTERVIEW)
    assert others == {("GET", URL), ("POST", URL), ("GET", f"{URL}/progress")}
    assert len(ONE_INTERVIEW) >= 5


@pytest.mark.parametrize("method,path", interview_endpoints())
def test_visitors_cannot_use_any_interview_endpoint(client, interview, llm, method, path):
    calls = len(llm.calls)
    assert_error(call(client, method, path, interview["id"]), 401, "not_logged_in")
    assert len(llm.calls) == calls


@pytest.mark.parametrize("method,path", ONE_INTERVIEW)
@pytest.mark.parametrize("question", [0, 1], ids=["answered question", "open question"])
def test_somebody_elses_interview_looks_as_if_it_does_not_exist(
    sam, eve, interview, llm, method, path, question
):
    calls = len(llm.calls)
    question_id = interview["questions"][question]["id"]
    theirs = call(eve, method, path, interview["id"], question_id)
    missing = call(eve, method, path, 999_999, question_id)

    assert_error(theirs, 404, "not_found")
    assert (theirs.status_code, theirs.json()) == (missing.status_code, missing.json())
    assert sam.get(f"{URL}/{interview['id']}").json() == interview
    assert len(llm.calls) == calls


def test_a_question_cannot_be_reached_through_ones_own_interview(sam, eve, interview):
    mine = eve.post(URL, json=NEW).json()
    path = f"{URL}/{{interview_id}}/questions/{{question_id}}/answer"
    response = call(eve, "POST", path, mine["id"], interview["questions"][1]["id"])
    assert_error(response, 404, "not_found")
    assert sam.get(f"{URL}/{interview['id']}").json() == interview


def test_the_list_and_its_total_include_only_ones_own(sam, eve, interview):
    assert eve.get(URL).json() == {"items": [], "total": 0, "limit": 20, "offset": 0}
    mine = eve.post(URL, json=NEW).json()
    for browser, own in ((sam, interview), (eve, mine)):
        page = browser.get(URL).json()
        assert ([item["id"] for item in page["items"]], page["total"]) == ([own["id"]], 1)


def test_an_interview_takes_the_name_of_its_account(sam, eve, interview):
    assert interview["candidate_name"] == "Sam"
    assert eve.post(URL, json=NEW).json()["candidate_name"] == "Eve"


def test_an_interview_can_be_resumed_after_logging_in_again(sam, device, interview):
    assert sam.post(f"{AUTH}/logout").status_code == 204
    assert_error(sam.get(f"{URL}/{interview['id']}"), 401, "not_logged_in")

    phone = device()
    log_in(phone, {"email": "sam@example.com", "password": "correct horse battery"})
    question = interview["questions"][0]["id"]
    body = phone.post(f"{URL}/{interview['id']}/questions/{question}/evaluation").json()
    assert body["questions"][0]["status"] == "evaluated"


def test_the_database_refuses_an_interview_without_an_owner(engine):
    insert = (
        "INSERT INTO interviews (account_id, candidate_name, role, experience, level, difficulty, "
        "status, created_at) VALUES (:owner, 'Sam', 'Dev', 1, 'Beginner', 'Basic', "
        "'in_progress', now())"
    )
    for owner in (None, 999):
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(insert), {"owner": owner})


def test_services_need_an_owner_to_use_the_database():
    """A forgotten owner must be an error, never a query for everybody's interviews."""
    signatures = {
        name: inspect.signature(function).parameters
        for name, function in inspect.getmembers(interviews, inspect.isfunction)
        if function.__module__ == interviews.__name__
    }
    using_database = {name: p for name, p in signatures.items() if "db" in p}
    assert len(using_database) >= 7
    for name, parameters in using_database.items():
        assert "owner" in parameters, name
        assert parameters["owner"].default is inspect.Parameter.empty, name
