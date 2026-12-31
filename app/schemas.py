"""The shapes the API accepts and returns."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    computed_field,
)

from app.models import Difficulty, InterviewStatus, Level, LoginSession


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


SearchText = Annotated[
    str, StringConstraints(max_length=100), AfterValidator(reject_null_characters)
]


def check_password_length(password: SecretStr) -> SecretStr:
    if not 12 <= len(password.get_secret_value()) <= 128:
        raise ValueError("Password must be 12 to 128 characters long")
    return password


def normalise_email(email: str) -> str:
    # Not every mail server accepts other characters, and lowercasing them is ambiguous.
    if not email.isascii():
        raise ValueError("Email address must use only unaccented English letters")
    # Lowercase, so that one address cannot have two accounts.
    return email.lower()


EmailAddress = Annotated[EmailStr, AfterValidator(normalise_email)]
NewPassword = Annotated[SecretStr, AfterValidator(check_password_length)]


class RequestBody(BaseModel):
    # Refuse unknown fields. Ignoring them would hide mistakes such as a misspelt option.
    model_config = ConfigDict(extra="forbid")


class SignUp(RequestBody):
    name: ShortText
    email: EmailAddress
    password: NewPassword = Field(description="12 to 128 characters")


class LogIn(RequestBody):
    email: EmailAddress
    password: SecretStr = Field(max_length=128)


class AccountDelete(RequestBody):
    password: SecretStr = Field(max_length=128)


class EmailRequest(RequestBody):
    email: EmailAddress


class TokenRequest(RequestBody):
    token: SecretStr = Field(max_length=200, description="The code from the email")


class PasswordReset(TokenRequest):
    password: NewPassword = Field(description="The new password, 12 to 128 characters")


class Message(BaseModel):
    message: str


class AccountOut(BaseModel):
    name: str
    email: str
    csrf_token: str = Field(description="Send as the X-CSRF-Token header with every change")

    @classmethod
    def from_session(cls, session: LoginSession) -> "AccountOut":
        return cls(
            name=session.account.name,
            email=session.account.email,
            csrf_token=session.csrf_token,
        )


class SiteOut(BaseModel):
    contact_email: str | None


class InterviewCreate(RequestBody):
    role: ShortText
    experience: int = Field(ge=0, le=50, description="Years of experience")
    difficulty: Difficulty | None = Field(
        default=None, description="Leave out to use the difficulty suggested by the level"
    )


class AnswerCreate(RequestBody):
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
    question_scores: list[float | None] = Field(
        description="In question order. Null for a question without an evaluation"
    )
    created_at: datetime


class InterviewDetail(InterviewSummary):
    questions: list[QuestionOut]


class InterviewPage(BaseModel):
    items: list[InterviewSummary]
    total: int
    limit: int
    offset: int


class ScoredInterview(BaseModel):
    """An interview's overall score, and its average in each category."""

    id: int
    role: str
    created_at: datetime
    overall_score: float
    technical_correctness: float
    completeness: float
    relevance: float
    depth: float
    clarity: float


class Progress(BaseModel):
    scored: list[ScoredInterview] = Field(
        description="The latest interviews with the current rubric, oldest first"
    )
    interviews_left_today: int
    new_day_at: datetime = Field(description="When the daily limit starts again")


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None
    retry_at: datetime | None = Field(default=None, description="When to try again")


class ErrorResponse(BaseModel):
    error: ErrorBody
