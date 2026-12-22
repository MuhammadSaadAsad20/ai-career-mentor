"""Database tables. Every change here needs an Alembic migration."""

from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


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


class UTCDateTime(TypeDecorator):
    """SQLite drops time zones, so store UTC and put the zone back when reading."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect):
        return value.replace(tzinfo=timezone.utc) if value else None


class Base(DeclarativeBase):
    pass


class Interview(Base):
    __tablename__ = "interviews"

    id: Mapped[int] = mapped_column(primary_key=True)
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
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=lambda: datetime.now(timezone.utc)
    )

    questions: Mapped[list["Question"]] = relationship(
        back_populates="interview",
        cascade="all, delete-orphan",
        order_by="Question.question_number",
    )


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("interview_id", "question_number", name="uq_questions_interview_number"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("interviews.id"))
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
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    answer_text: Mapped[str] = mapped_column(Text)

    question: Mapped[Question] = relationship(back_populates="answer")
    evaluation: Mapped["Evaluation | None"] = relationship(
        back_populates="answer", cascade="all, delete-orphan"
    )


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (UniqueConstraint("answer_id", name="uq_evaluations_answer"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    answer_id: Mapped[int] = mapped_column(ForeignKey("answers.id"))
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
