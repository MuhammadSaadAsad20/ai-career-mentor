"""What LLM calls cost, and the monthly cap."""

import os
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.llm import TokenUsage
from app.main import app
from tests.databases import ROOT
from tests.test_accounts import assert_error

URL = "/api/v1/interviews"
NEW = {"role": "Engineer", "experience": 3}
NORMAL = Decimal("0.0008")  # 1000 input and 500 output tokens.
ESTIMATE = Decimal("0.029")  # Two attempts, because one retry is allowed.


@pytest.fixture
def sam(candidate):
    return candidate("Sam")


@pytest.fixture
def usage(engine):
    def read():
        with engine.connect() as db:
            return db.execute(text("SELECT * FROM llm_usage ORDER BY id")).all()

    return read


@pytest.fixture
def spend(engine, clock):
    """Record earlier spending, at the fake clock's time unless told otherwise."""

    def insert(dollars, at=None):
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO llm_usage (purpose, state, cost_usd, created_at) "
                    "VALUES ('evaluate_answer', 'succeeded', :cost, :at)"
                ),
                {"cost": Decimal(dollars), "at": at or clock.now},
            )

    return insert


def answer(browser, interview, number=1):
    question = interview["questions"][number - 1]["id"]
    url = f"{URL}/{interview['id']}/questions/{question}/answer"
    return browser.post(url, json={"answer_text": "My answer"})


# Recording


def test_every_call_is_recorded_with_its_cost(sam, usage, clock):
    interview = sam.post(URL, json=NEW).json()
    clock.advance(minutes=5)
    answer(sam, interview)
    first, second = usage()
    assert (first.purpose, second.purpose) == ("generate_questions", "evaluate_answer")
    assert (second.state, second.input_tokens, second.output_tokens) == ("succeeded", 1000, 500)
    assert (first.cost_usd, second.cost_usd) == (NORMAL, NORMAL)
    assert first.account_id == second.account_id is not None
    assert (second.created_at - first.created_at).seconds == 300


@pytest.mark.parametrize("tokens,cost", [
    (TokenUsage(1_000_000, 0), "0.20"),
    (TokenUsage(0, 1_000_000), "1.20"),
    (TokenUsage(1_000_000, 0, cached_tokens=1_000_000), "0.02"),
    (TokenUsage(1_000_000, 0, cache_write_tokens=1_000_000), "0.25"),
    (TokenUsage(1000, 500, lost_attempts=1), "0.0153"),
    (None, "0.029"),
])
def test_the_cost_follows_the_prices(sam, llm, usage, tokens, cost):
    llm.tokens = tokens
    sam.post(URL, json=NEW)
    assert usage()[0].cost_usd == Decimal(cost)


def test_a_failed_call_is_recorded_at_the_estimate(sam, llm, usage):
    llm.fail = True
    assert_error(sam.post(URL, json=NEW), 502, "llm_unavailable")
    [row] = usage()
    assert (row.state, row.input_tokens, row.cost_usd) == ("failed", None, ESTIMATE)


def test_an_unusable_set_of_questions_still_costs_its_tokens(sam, llm, usage):
    llm.questions = ["Only one?"]
    sam.post(URL, json=NEW)
    [row] = usage()
    assert (row.state, row.input_tokens, row.cost_usd) == ("failed", 1000, NORMAL)


def test_a_running_call_already_counts(sam, llm, usage):
    """So a crash in the middle cannot hide what the call cost."""
    seen = []
    llm.during_call = lambda: seen.extend(usage())
    sam.post(URL, json=NEW)
    assert [(row.state, row.cost_usd) for row in seen] == [("reserved", ESTIMATE)]


def test_an_unexpected_error_is_recorded(sam, llm, usage):
    def crash():
        raise RuntimeError("bug")

    llm.during_call = crash
    assert_error(sam.post(URL, json=NEW), 500, "internal_error")
    assert (usage()[0].state, usage()[0].cost_usd) == ("failed", ESTIMATE)


def test_deleting_an_interview_keeps_its_cost(sam, llm, usage):
    interview = sam.post(URL, json=NEW).json()
    answer(sam, interview)
    before = [row.cost_usd for row in usage()]
    sam.delete(f"{URL}/{interview['id']}")
    assert [row.cost_usd for row in usage()] == before == [NORMAL, NORMAL]

    # Also when the result arrives after the deletion.
    interview = sam.post(URL, json=NEW).json()
    llm.during_call = lambda: sam.delete(f"{URL}/{interview['id']}")
    answer(sam, interview)
    assert (usage()[-1].state, usage()[-1].cost_usd) == ("succeeded", NORMAL)


# The cap


def test_at_the_cap_nobody_can_start_an_interview(sam, candidate, llm, spend):
    spend("9.9999")
    assert sam.post(URL, json=NEW).status_code == 201
    calls = len(llm.calls)
    for browser in (sam, candidate("Eve")):
        assert_error(browser.post(URL, json=NEW), 503, "monthly_cap_reached")
    assert len(llm.calls) == calls


def test_at_the_cap_a_started_interview_can_be_finished(sam, llm, spend):
    interview = sam.post(URL, json=NEW).json()
    spend("10")
    llm.fail = True
    answer(sam, interview)
    llm.fail = False
    question = interview["questions"][0]["id"]
    retried = sam.post(f"{URL}/{interview['id']}/questions/{question}/evaluation")
    assert retried.json()["questions"][0]["status"] == "evaluated"
    for number in range(2, 6):
        body = answer(sam, interview, number).json()
    assert body["status"] == "completed"


def test_the_cap_resets_with_the_month_in_utc(candidate, clock, spend):
    clock.now = datetime(2026, 1, 31, 23, 59, 59, tzinfo=timezone.utc)
    sam = candidate("Sam")
    spend("10", at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    spend("10", at=datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc))
    assert_error(sam.post(URL, json=NEW), 503, "monthly_cap_reached")
    clock.advance(seconds=1)
    assert sam.post(URL, json=NEW).status_code == 201


def test_the_cap_can_be_changed(sam, spend, monkeypatch):
    spend("10")
    monkeypatch.setenv("MONTHLY_SPENDING_CAP_USD", "10.01")
    get_settings.cache_clear()
    assert sam.post(URL, json=NEW).status_code == 201


# Settings and the command


@pytest.mark.parametrize("name,value", [
    ("OPENAI_MODEL", "a-model-without-a-price"),
    ("MONTHLY_SPENDING_CAP_USD", "-1"),
    ("LLM_TIMEOUT_SECONDS", "151"),  # Could outlive its reservation.
])
def test_the_app_refuses_to_start_with_wrong_settings(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    with pytest.raises(ValueError, match=f"(?i){name}"):
        with TestClient(app):
            pass


def test_the_command_shows_this_months_spending(engine, spend):
    now = datetime.now(timezone.utc)
    spend("1.25", at=now)
    spend("2.5", at=now)
    spend("4", at=now.replace(year=now.year - 1))
    url = engine.url.render_as_string(hide_password=False)
    result = subprocess.run(
        [sys.executable, ROOT / "scripts" / "show_spending.py"],
        env=os.environ | {"DATABASE_URL": url}, capture_output=True, text=True, check=True,
    )
    assert f"{now:%B %Y} (UTC): $3.7500 of $10.00" in result.stdout
