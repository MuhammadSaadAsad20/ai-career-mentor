"""The shapes the API accepts and returns."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
)

from app.models import Difficulty, InterviewStatus, Level


def reject_null_characters(text: str) -> str:
    if "\x00" in text:  # PostgreSQL cannot store it.
        raise ValueError("Text must not contain null characters")
    return text


ShortText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(reject_null_characters),
]
AnswerText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000),
    AfterValidator(reject_null_characters),
]


class InterviewCreate(BaseModel):
    candidate_name: ShortText
    role: ShortText
    experience: int = Field(ge=0, le=50, description="Years of experience")
    difficulty: Difficulty | None = Field(
        default=None, description="Leave out to use the difficulty suggested by the level"
    )


class AnswerCreate(BaseModel):
    answer_text: AnswerText


class FromDatabase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EvaluationOut(FromDatabase):
    score: float
    technical_correctness: int
    completeness: int
    relevance: int
    depth: int | None
    clarity: int | None
    evaluator_certainty: Literal["low", "medium", "high"] | None
    strengths: list[str]
    improvements: list[str]
    better_answer: str


class AnswerOut(FromDatabase):
    answer_text: str
    evaluation: EvaluationOut | None


class QuestionOut(FromDatabase):
    id: int
    question_number: int
    question_text: str
    skipped: bool
    answer: AnswerOut | None

    @computed_field
    @property
    def status(self) -> Literal["unanswered", "skipped", "pending_evaluation", "evaluated"]:
        if self.skipped:
            return "skipped"
        if self.answer is None:
            return "unanswered"
        return "evaluated" if self.answer.evaluation else "pending_evaluation"


class InterviewSummary(FromDatabase):
    id: int
    candidate_name: str
    role: str
    experience: int
    level: Level
    difficulty: Difficulty
    status: InterviewStatus
    rubric_version: int | None = Field(description="Null if scored before rubric version 1")
    overall_score: float | None
    legacy_score: float | None = Field(description="Not comparable with overall_score")
    created_at: datetime


class InterviewDetail(InterviewSummary):
    questions: list[QuestionOut]


class InterviewPage(BaseModel):
    items: list[InterviewSummary]
    total: int
    limit: int
    offset: int


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
