"""Database tables. Every change here needs an Alembic migration."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Level(StrEnum):
    BEGINNER = "Beginner"
    INTERMEDIATE = "Intermediate"
    ADVANCED = "Advanced"


class Difficulty(StrEnum):
    BASIC = "Basic"
    MEDIUM = "Medium"
    HARD = "Hard"


class InterviewStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TokenPurpose(StrEnum):
    CONFIRM_EMAIL = "confirm_email"
    RESET_PASSWORD = "reset_password"


class LLMPurpose(StrEnum):
    GENERATE_QUESTIONS = "generate_questions"
    EVALUATE_ANSWER = "evaluate_answer"


class UsageState(StrEnum):
    RESERVED = "reserved"  # Running now, or interrupted by a crash.
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Base(DeclarativeBase):
    pass


class Interview(Base):
    __tablename__ = "interviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE", name="fk_interviews_account"), index=True
    )
    # Copied from the account, so an interview keeps the name it was created with.
    candidate_name: Mapped[str] = mapped_column(String)
    role: Mapped[str] = mapped_column(String)
    experience: Mapped[int]
    level: Mapped[str] = mapped_column(String)
    difficulty: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    # Null means the interview was scored before rubric version 1.
    rubric_version: Mapped[int | None]
    # Null until the interview is completed. An unfinished interview has no score, not a zero.
    overall_score: Mapped[float | None]
    # Kept apart from overall_score so the two can never be compared or averaged by accident.
    legacy_score: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    questions: Mapped[list["Question"]] = relationship(
        back_populates="interview",
        cascade="all, delete-orphan",
        order_by="Question.question_number",
    )

    @property
    def question_scores(self) -> list[float | None]:
        answers = [question.answer for question in self.questions]
        return [a.evaluation.score if a and a.evaluation else None for a in answers]


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("interview_id", "question_number", name="uq_questions_interview_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id", ondelete="CASCADE"))
    question_number: Mapped[int]
    question_text: Mapped[str] = mapped_column(Text)
    skipped: Mapped[bool] = mapped_column(default=False, server_default=false())

    interview: Mapped[Interview] = relationship(back_populates="questions")
    answer: Mapped["Answer | None"] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class Answer(Base):
    """A submitted answer. Without an evaluation, its evaluation is pending."""

    __tablename__ = "answers"
    __table_args__ = (UniqueConstraint("question_id", name="uq_answers_question"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    answer_text: Mapped[str] = mapped_column(Text)

    question: Mapped[Question] = relationship(back_populates="answer")
    evaluation: Mapped["Evaluation | None"] = relationship(
        back_populates="answer", cascade="all, delete-orphan"
    )


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (UniqueConstraint("answer_id", name="uq_evaluations_answer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    answer_id: Mapped[int] = mapped_column(ForeignKey("answers.id", ondelete="CASCADE"))
    # Weighted from the category scores, except in legacy interviews, where the LLM chose it.
    score: Mapped[float]
    technical_correctness: Mapped[int]
    completeness: Mapped[int]
    relevance: Mapped[int]
    # The last three did not exist before rubric version 1.
    depth: Mapped[int | None]
    clarity: Mapped[int | None]
    evaluator_certainty: Mapped[str | None] = mapped_column(String)
    strengths: Mapped[list[str]] = mapped_column(JSON)
    improvements: Mapped[list[str]] = mapped_column(JSON)
    better_answer: Mapped[str] = mapped_column(Text)

    answer: Mapped[Answer] = relationship(back_populates="evaluation")


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("email", name="uq_accounts_email"),
        # Makes the unique constraint ignore case, even if some code forgets to.
        CheckConstraint("email = lower(email)", name="ck_accounts_email_lowercase"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)
    password_hash: Mapped[str] = mapped_column(String)
    # Null until the Candidate proves that the address is theirs.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EmailToken(Base):
    """A one-time code sent by email. See app/services/tokens.py."""

    __tablename__ = "email_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_email_tokens_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String)
    token_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    """One logged-in browser. See app/services/sessions.py."""

    __tablename__ = "sessions"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_sessions_token_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String)
    csrf_token: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    account: Mapped[Account] = relationship()


class RateLimitEvent(Base):
    """One counted action. See app/services/rate_limits.py."""

    __tablename__ = "rate_limit_events"
    __table_args__ = (Index("ix_rate_limit_events_key_time", "key_hash", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LLMUsage(Base):
    """One LLM call and its cost. See app/services/usage.py."""

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Null after the account is deleted. The spending still counts.
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), index=True
    )
    purpose: Mapped[str] = mapped_column(String)
    # Only for evaluations. Null again after the answer is deleted.
    answer_id: Mapped[int | None] = mapped_column(
        ForeignKey("answers.id", ondelete="SET NULL", name="fk_llm_usage_answer"), index=True
    )
    state: Mapped[str] = mapped_column(String)
    # Null if the call failed without reporting them.
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(16, 10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
