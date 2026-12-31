"""Limits on repeated actions, counted in PostgreSQL."""

import hashlib
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.errors import RateLimitedError
from app.models import RateLimitEvent

# Older events are deleted by app/services/cleanup.py.
LONGEST_WINDOW = timedelta(days=1)


def count_or_refuse(
    db: Session, clock: Clock, *, action: str, key: str, limit: int, window: timedelta
) -> RateLimitEvent:
    """Record one more action for `key`, or raise if it reached `limit` within `window`.

    Until the caller's transaction ends, other requests for the same action and key wait here.
    They can therefore neither pass the limit together nor act on the same key at once.

    Delete the returned event if the action turns out not to count.
    """
    if window > LONGEST_WINDOW:
        raise ValueError("The window is longer than events are kept.")
    # Hashed because the key can be the email address of somebody without an account.
    key_hash = hashlib.sha256(f"{action}:{key}".encode()).hexdigest()
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key_hash, 0))))

    now = clock()
    recent = db.scalars(
        select(RateLimitEvent.created_at)
        .where(RateLimitEvent.key_hash == key_hash, RateLimitEvent.created_at > now - window)
        .order_by(RateLimitEvent.created_at.desc())
        .limit(limit)
    ).all()
    if len(recent) == limit:
        raise RateLimitedError(
            "Too many requests. Please try again later.", retry_at=recent[-1] + window
        )
    event = RateLimitEvent(key_hash=key_hash, created_at=now)
    db.add(event)
    return event
