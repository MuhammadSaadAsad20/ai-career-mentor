"""Try the whole app without an OpenAI key and without paying: python scripts/demo.py

It uses its own database, so nothing here mixes with your real interviews. The questions and the
feedback are canned, and say so. Open http://127.0.0.1:8001 and log in with the address and
password that it prints, or sign up yourself. The ready-made account has a few made-up interviews.
"""

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import Session

from app.config import get_settings

PORT = 8001
DATABASE = "career_mentor_demo"
# Only in the demo's own database, which only this computer can reach.
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "five rings of light"

real_url = make_url(get_settings().database_url)
demo_url = real_url.set(database=DATABASE).render_as_string(hide_password=False)
os.environ["DATABASE_URL"] = demo_url
os.environ["APP_URL"] = f"http://127.0.0.1:{PORT}"
get_settings.cache_clear()

from app.llm import AnswerAssessment, LLMReply, TokenUsage, get_llm
from app.main import app
from app.models import Account, Answer, Evaluation, Interview, InterviewStatus, Question
from app.services.levels import determine_level, suggest_difficulty
from app.services.passwords import hash_password
from app.services.scoring import CURRENT_RUBRIC_VERSION, RUBRICS, score_answer, score_interview

QUESTIONS = [
    "[Demo] What does a {role} need to know about how data moves through a system?",
    "[Demo] When would you add a cache, and what can go wrong with it?",
    "[Demo] How do you decide what to test, and what to leave out?",
    "[Demo] Describe how you would find the cause of an error that only happens sometimes.",
    "[Demo] What would you check before releasing a risky change as a {role}?",
]
# Days ago, role, years of experience, and five category scores for each answered question, in the
# order of the rubric.
HISTORY = [
    (33, "Junior developer", 1, ["43623", "54735", "32512", "44624"]),
    (26, "Backend engineer", 2, ["54735", "65836", "43614", "55735", "64726"]),
    (17, "Backend engineer", 2, ["65846", "76847", "54725", "76857", "65736"]),
    (9, "Data engineer", 3, ["76847", "65935", "87957", "54736"]),
    (3, "Backend engineer", 3, ["87968", "98978", "65846", "87957", "98a89"]),
]


class DemoLLM:
    """Longer answers score higher, which is enough to see different results."""

    def generate_questions(self, *, role: str, level: str, difficulty: str) -> LLMReply[list[str]]:
        time.sleep(2)
        questions = [question.format(role=role) for question in QUESTIONS]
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


def past_interview(
    account: Account, now: datetime, days: int, role: str, years: int, answers: list[str]
) -> Interview:
    level = determine_level(years)
    questions = [
        Question(question_number=number, question_text=text.format(role=role))
        for number, text in enumerate(QUESTIONS, start=1)
    ]
    scores = []
    for question, digits in zip(questions, answers):
        categories = {
            name: int(digit, 11) for name, digit in zip(RUBRICS[CURRENT_RUBRIC_VERSION], digits)
        }
        scores.append(score_answer(categories, CURRENT_RUBRIC_VERSION))
        question.answer = Answer(
            answer_text="[Demo] A made-up answer, so that there is something to look at.",
            evaluation=Evaluation(
                score=scores[-1],
                evaluator_certainty="high",
                strengths=["Demo feedback: what this answer did well would be here."],
                improvements=["Demo feedback: the most useful thing to improve would be here."],
                better_answer="A stronger example answer from the AI would appear here.",
                **categories,
            ),
        )
    for question in questions[len(answers) :]:
        question.skipped = True
    return Interview(
        account_id=account.id,
        candidate_name=account.name,
        role=role,
        experience=years,
        level=level,
        difficulty=suggest_difficulty(level),
        status=InterviewStatus.COMPLETED,
        rubric_version=CURRENT_RUBRIC_VERSION,
        overall_score=score_interview(scores),
        created_at=now - timedelta(days=days),
        questions=questions,
    )


def add_demo_account() -> None:
    engine = create_engine(demo_url)
    with Session(engine) as db:
        if db.scalar(select(Account.id).where(Account.email == DEMO_EMAIL)) is None:
            now = datetime.now(timezone.utc)
            account = Account(
                name="Demo candidate",
                email=DEMO_EMAIL,
                password_hash=hash_password(DEMO_PASSWORD),
                confirmed_at=now,
                created_at=now,
            )
            db.add(account)
            db.flush()
            for past in HISTORY:
                db.add(past_interview(account, now, *past))
                db.flush()  # One by one, so that later interviews have larger IDs.
            db.commit()
    engine.dispose()


if __name__ == "__main__":
    prepare_database()
    add_demo_account()
    app.dependency_overrides[get_llm] = DemoLLM
    print(f"\nDemo: http://127.0.0.1:{PORT}\nLog in with {DEMO_EMAIL} and: {DEMO_PASSWORD}")
    print("Its emails: http://127.0.0.1:8025\n")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
