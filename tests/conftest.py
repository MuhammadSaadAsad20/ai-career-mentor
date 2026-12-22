from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import build_engine, get_db
from app.errors import LLMError
from app.llm import AnswerAssessment, get_llm
from app.main import app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """A test that forgets a fixture gets an empty database and no key, never the real ones."""
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'unused.db').as_posix()}")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def migrate(url: str, revision: str) -> None:
    config = Config(ROOT / "alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, revision)


def assessment(**overrides) -> AnswerAssessment:
    fields = dict(
        technical_correctness=8, completeness=6, relevance=10, depth=4, clarity=8,
        evaluator_certainty="high",
        strengths=["clear"], improvements=["add an example"], better_answer="A model answer.",
    )
    return AnswerAssessment(**(fields | overrides))


class FakeLLM:
    """Stands in for OpenAI. Set `fail` to simulate an outage."""

    def __init__(self):
        self.fail = False
        self.questions = [f"Question {n}?" for n in range(1, 6)]
        self.assessment = assessment()
        self.calls: list[tuple[str, dict]] = []
        # Replace to make something happen while the LLM is "thinking".
        self.during_call = lambda: None

    def _call(self, name: str, **data) -> None:
        self.calls.append((name, data))
        self.during_call()
        if self.fail:
            raise LLMError("The AI service is unavailable.")

    def generate_questions(self, **data) -> list[str]:
        self._call("generate_questions", **data)
        return self.questions

    def evaluate_answer(self, **data) -> AnswerAssessment:
        self._call("evaluate_answer", **data)
        return self.assessment


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def engine(tmp_path) -> Engine:
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    migrate(url, "head")
    engine = build_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine, llm) -> TestClient:
    def test_db():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides = {get_db: test_db, get_llm: lambda: llm}
    # Return a 500 response instead of raising, as a real server does.
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides = {}
