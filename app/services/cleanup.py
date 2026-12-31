"""Remove records that nobody can use any more. Running it at any time, or twice, is safe."""

from datetime import timedelta

from sqlalchemy import delete, or_
from sqlalchemy.orm import Session

from app.clock import Clock
from app.models import Account, EmailToken, LoginSession, RateLimitEvent
from app.services.rate_limits import LONGEST_WINDOW
from app.services.sessions import MAX_AGE, MAX_IDLE

UNCONFIRMED_ACCOUNTS_KEPT = timedelta(days=7)


def clean_up(db: Session, clock: Clock) -> dict[str, int]:
    """Return how many records of each kind were removed."""
    now = clock()
    unusable = {
        "expired sessions": delete(LoginSession).where(
            or_(
                LoginSession.created_at <= now - MAX_AGE,
                LoginSession.last_used_at <= now - MAX_IDLE,
            )
        ),
        "expired or used email codes": delete(EmailToken).where(
            or_(EmailToken.expires_at <= now, EmailToken.used_at.is_not(None))
        ),
        # Signing up again restarts the seven days.
        "unconfirmed accounts": delete(Account).where(
            Account.confirmed_at.is_(None),
            Account.created_at <= now - UNCONFIRMED_ACCOUNTS_KEPT,
        ),
        "old sign-in and email attempts": delete(RateLimitEvent).where(
            RateLimitEvent.created_at <= now - LONGEST_WINDOW
        ),
    }
    removed = {}
    for kind, statement in unusable.items():
        removed[kind] = db.execute(statement).rowcount
        db.commit()  # One at a time, to hold few locks while the app is running.
    return removed
