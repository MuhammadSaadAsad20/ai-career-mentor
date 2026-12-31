"""Try the whole app without an OpenAI key and without paying: python scripts/demo.py

It uses its own database, so nothing here mixes with your real interviews. The questions and the
feedback are canned, and say so. Open http://127.0.0.1:8001
"""

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text

from app.config import get_settings

PORT = 8001
DATABASE = "career_mentor_demo"

real_url = make_url(get_settings().database_url)
demo_url = real_url.set(database=DATABASE).render_as_string(hide_password=False)
os.environ["DATABASE_URL"] = demo_url
os.environ["APP_URL"] = f"http://127.0.0.1:{PORT}"
get_settings.cache_clear()

from app.llm import AnswerAssessment, LLMReply, TokenUsage, get_llm
from app.main import app


class DemoLLM:
    """Longer answers score higher, which is enough to see different results."""

    def generate_questions(self, *, role: str, level: str, difficulty: str) -> LLMReply[list[str]]:
        time.sleep(2)
        questions = [
            f"[Demo] What does a {role} need to know about how data moves through a system?",
            "[Demo] When would you add a cache, and what can go wrong with it?",
            "[Demo] How do you decide what to test, and what to leave out?",
            "[Demo] Describe how you would find the cause of an error that only happens sometimes.",
            f"[Demo] What would you check before releasing a risky change as a {role}?",
        ]
        return LLMReply(questions, TokenUsage(0, 0))

    def evaluate_answer(self, *, role: str, question: str, answer: str) -> LLMReply:
        time.sleep(3)
        words = len(answer.split())
        base = min(8, 2 + words // 12)
        assessment = AnswerAssessment(
            technical_correctness=min(10, base + 1),
            completeness=base,
            relevance=min(10, base + 2),
            depth=max(0, base - 2),
            clarity=min(10, base + 1),
            evaluator_certainty="low" if words < 10 else "high",
            strengths=[f"Demo feedback: your answer has {words} words."],
            improvements=["Demo feedback: no AI read this answer. The score depends on its length."],
            better_answer="A stronger example answer from the AI would appear here.",
        )
        return LLMReply(assessment, TokenUsage(0, 0))


def prepare_database() -> None:
    server = create_engine(real_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        exists = text("SELECT 1 FROM pg_database WHERE datname = :name")
        if connection.scalar(exists, {"name": DATABASE}) is None:
            connection.execute(text(f'CREATE DATABASE "{DATABASE}"'))
    server.dispose()
    config = Config(ROOT / "alembic.ini")
    config.attributes["database_url"] = demo_url
    command.upgrade(config, "head")


if __name__ == "__main__":
    prepare_database()
    app.dependency_overrides[get_llm] = DemoLLM
    print(f"\nDemo: http://127.0.0.1:{PORT}\nIts emails: http://127.0.0.1:8025\n")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
