"""What LLM calls cost, and the limits on them: per month, per account and per answer.

Each call is reserved in the database before it starts, at a cautious estimate, and corrected
when it ends. If the app crashes in between, the estimate stays, so spending is never missed.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.config import LLM_CALL_EXPIRES_MINUTES, get_settings
from app.errors import (
    ConflictError,
    DailyLimitError,
    EvaluationLimitError,
    LLMError,
    NotLoggedInError,
    SpendingCapError,
)
from app.llm import TokenUsage
from app.models import Account, Answer, LLMPurpose, LLMUsage, UsageState

# For an attempt that reports no tokens, such as a timeout. OpenAI may still charge for it. This is
# well above a normal call, whose input is an answer of at most 10,000 characters.
ESTIMATED_INPUT_TOKENS = 10_000
ESTIMATED_OUTPUT_TOKENS = 10_000

INTERVIEWS_PER_DAY = 3
EVALUATIONS_PER_DAY = 5


def require_budget(db: Session, clock: Clock) -> None:
    """Checked only when an interview is created, so that started ones can always be finished."""
    if spent_this_month(db, clock) >= get_settings().monthly_spending_cap_usd:
        raise SpendingCapError(
            "New interviews are paused until next month, because the service has reached its "
            "monthly budget. You can still finish the interviews you have started."
        )


def spent_this_month(db: Session, clock: Clock) -> Decimal:
    month = select(func.sum(LLMUsage.cost_usd)).where(LLMUsage.created_at >= month_start(clock()))
    return db.scalar(month) or Decimal(0)


def month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def lock_account(db: Session, owner: Account) -> bool:
    """Lock the account, so that it cannot be deleted before the commit. False if it already was.

    Always lock in this order, or two requests can wait for each other forever: the account,
    then the interview, then the usage record.
    """
    query = select(Account.id).where(Account.id == owner.id).with_for_update(key_share=True)
    return db.scalar(query) is not None


def reserve_interview(db: Session, clock: Clock, owner: Account) -> LLMUsage:
    """Take one of today's places before generating questions. The caller commits.

    The account's lock makes simultaneous requests take turns, so they cannot pass the limit
    together. A failed call gives its place back.
    """
    if not lock_account(db, owner):
        raise NotLoggedInError("Log in to continue.")
    now = clock()
    if interviews_left(db, now, owner) == 0:
        raise DailyLimitError(
            f"You can start {INTERVIEWS_PER_DAY} interviews per day. Please come back tomorrow.",
            retry_at=day_start(now) + timedelta(days=1),
        )
    return _reserve(db, now, owner, LLMPurpose.GENERATE_QUESTIONS)


def interviews_left(db: Session, now: datetime, owner: Account) -> int:
    """How many more interviews this account can start today."""
    taken = db.scalar(
        select(func.count())
        .select_from(LLMUsage)
        .where(
            LLMUsage.account_id == owner.id,
            LLMUsage.purpose == LLMPurpose.GENERATE_QUESTIONS,
            LLMUsage.created_at >= day_start(now),
            or_(LLMUsage.state == UsageState.SUCCEEDED, _is_running(now)),
        )
    )
    return max(0, INTERVIEWS_PER_DAY - taken)


def reserve_evaluation(db: Session, clock: Clock, owner: Account, answer: Answer) -> LLMUsage:
    """Start one evaluation of an answer. Lock its interview first, and commit afterwards."""
    now = clock()
    earlier = select(func.count()).select_from(LLMUsage).where(LLMUsage.answer_id == answer.id)
    if db.scalar(earlier.where(_is_running(now))):
        raise ConflictError("This answer is being evaluated right now. Please wait a moment.")
    if db.scalar(earlier.where(LLMUsage.created_at >= day_start(now))) >= EVALUATIONS_PER_DAY:
        raise EvaluationLimitError(
            "This answer has reached today's limit of evaluation attempts. It is saved, and you "
            "can try again tomorrow.",
            retry_at=day_start(now) + timedelta(days=1),
        )
    return _reserve(db, now, owner, LLMPurpose.EVALUATE_ANSWER, answer)


def day_start(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _is_running(now: datetime):
    """An older reservation was left behind by a crash, and must not block anything for good."""
    expiry = timedelta(minutes=LLM_CALL_EXPIRES_MINUTES)
    return (LLMUsage.state == UsageState.RESERVED) & (LLMUsage.created_at > now - expiry)


def _reserve(
    db: Session, now: datetime, owner: Account, purpose: LLMPurpose, answer: Answer | None = None
) -> LLMUsage:
    usage = LLMUsage(
        account_id=owner.id,
        purpose=purpose,
        answer_id=answer.id if answer else None,
        state=UsageState.RESERVED,
        cost_usd=_estimate(attempts=get_settings().llm_max_retries + 1),
        created_at=now,
    )
    db.add(usage)
    return usage


def finish(usage: LLMUsage, state: UsageState, tokens: TokenUsage | None) -> None:
    """Record how a call ended. Without reported tokens, the estimate stays."""
    usage.state = state
    if tokens is not None:
        usage.input_tokens = tokens.input_tokens
        usage.output_tokens = tokens.output_tokens
        usage.cost_usd = cost_of(tokens)


@contextmanager
def recording_failure(db: Session, usage: LLMUsage) -> Iterator[None]:
    """If the call inside fails for any reason, record that before passing the error on."""
    try:
        yield
    except Exception as exc:
        db.rollback()
        finish(usage, UsageState.FAILED, exc.tokens if isinstance(exc, LLMError) else None)
        db.commit()
        raise


def cost_of(tokens: TokenUsage) -> Decimal:
    price = get_settings().price
    uncached = tokens.input_tokens - tokens.cached_tokens - tokens.cache_write_tokens
    per_million = (
        uncached * price.input
        + tokens.cached_tokens * price.cached_input
        + tokens.cache_write_tokens * price.cache_write
        + tokens.output_tokens * price.output
    )
    return per_million / 1_000_000 + _estimate(attempts=tokens.lost_attempts)


def _estimate(attempts: int) -> Decimal:
    price = get_settings().price
    per_million = (
        ESTIMATED_INPUT_TOKENS * price.cache_write + ESTIMATED_OUTPUT_TOKENS * price.output
    )
    return attempts * per_million / 1_000_000
