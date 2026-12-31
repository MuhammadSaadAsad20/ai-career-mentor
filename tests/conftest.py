import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.clock import get_clock
from app.config import get_settings
from app.database import build_engine, get_db
from app.emails import Email, get_email_sender
from app.errors import LLMError
from app.llm import AnswerAssessment, LLMReply, TokenUsage, get_llm
from app.main import app
from tests.databases import empty, migrate, temporary_database


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    """A test that forgets a fixture gets no key and an unreachable services, never real ones."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://nobody@127.0.0.1:1/unused_test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    monkeypatch.setenv("MONTHLY_SPENDING_CAP_USD", "10")
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "1")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def assessment(**overrides) -> AnswerAssessment:
    fields = dict(
        technical_correctness=8, completeness=6, relevance=10, depth=4, clarity=8,
        evaluator_certainty="high",
        strengths=["clear"], improvements=["add an example"], better_answer="A model answer.",
    )
    return AnswerAssessment(**(fields | overrides))


class FakeClock:
    """Stands still until a test moves it."""

    def __init__(self):
        self.now = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **duration) -> None:
        self.now += timedelta(**duration)


class FakeLLM:
    """Stands in for OpenAI. Set `fail` to simulate an outage."""

    def __init__(self):
        self.fail = False
        self.questions = [f"Question {n}?" for n in range(1, 6)]
        self.assessment = assessment()
        self.tokens = TokenUsage(input_tokens=1000, output_tokens=500)
        self.calls: list[tuple[str, dict]] = []
        # Replace to make something happen while the LLM is "thinking".
        self.during_call = lambda: None

    def _call(self, name: str, **data) -> None:
        self.calls.append((name, data))
        self.during_call()
        if self.fail:
            raise LLMError("The AI service is unavailable.")

    def generate_questions(self, **data) -> LLMReply[list[str]]:
        self._call("generate_questions", **data)
        return LLMReply(self.questions, self.tokens)

    def evaluate_answer(self, **data) -> LLMReply[AnswerAssessment]:
        self._call("evaluate_answer", **data)
        return LLMReply(self.assessment, self.tokens)


class FakeMailbox:
    """Keeps emails instead of sending them. Set `fail` to simulate an outage."""

    def __init__(self):
        self.fail = False
        self.emails: list[Email] = []

    def send(self, email: Email) -> None:
        if self.fail:
            raise ConnectionRefusedError(f"could not deliver to {email.to}: {email.body}")
        self.emails.append(email)


@pytest.fixture
def mailbox() -> FakeMailbox:
    return FakeMailbox()


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture(scope="session")
def migrated_engine() -> Engine:
    with temporary_database() as url:
        migrate(url, "head")
        engine = build_engine(url)
        yield engine
        engine.dispose()


@pytest.fixture
def engine(migrated_engine) -> Engine:
    """An empty database. Migrating once and emptying it for each test keeps tests fast."""
    empty(migrated_engine)
    return migrated_engine


@pytest.fixture
def device(engine, llm, clock, mailbox):
    """Make browsers, each with its own cookies."""

    def test_db():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    def make(address="203.0.113.5", base_url="https://testserver") -> TestClient:
        # HTTPS, because the session cookie is Secure. Return a 500 response instead of raising,
        # as a real server does.
        return TestClient(
            app, base_url=base_url, client=(address, 50000), raise_server_exceptions=False
        )

    app.dependency_overrides = {
        get_db: test_db,
        get_llm: lambda: llm,
        get_clock: lambda: clock,
        get_email_sender: lambda: mailbox,
    }
    yield make
    app.dependency_overrides = {}


@pytest.fixture
def client(device) -> TestClient:
    """A visitor who is not logged in."""
    return device()


@pytest.fixture
def candidate(device, mailbox):
    """Sign up a Candidate and return their logged-in browser."""

    def make(name="Sam") -> TestClient:
        details = {"email": f"{name.lower()}@example.com", "password": "correct horse battery"}
        browser = device()
        browser.post(f"{AUTH}/signup", json=details | {"name": name})
        browser.post(f"{AUTH}/verify-email", json={"token": code_in(mailbox.emails.pop())})
        log_in(browser, details)
        return browser

    return make


AUTH = "/api/v1/auth"


def code_in(email: Email) -> str:
    return re.search(r"^[\w-]{40,}$", email.body, re.MULTILINE).group()


def log_in(browser: TestClient, details: dict) -> None:
    """Log in and send the CSRF token from now on, as the web app will."""
    response = browser.post(f"{AUTH}/login", json=details)
    assert response.status_code == 200
    browser.headers["X-CSRF-Token"] = response.json()["csrf_token"]
