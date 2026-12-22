"""Random tokens, and the one-time ones sent by email.

Only a hash is stored, so somebody who reads the database cannot use the tokens. A fast hash is
enough because a token is 256 random bits, which cannot be guessed the way a password can.
"""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.errors import InvalidTokenError
from app.models import Account, EmailToken, TokenPurpose

LIFETIMES = {
    TokenPurpose.CONFIRM_EMAIL: timedelta(hours=24),
    TokenPurpose.RESET_PASSWORD: timedelta(hours=1),
}


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, clock: Clock, account: Account, purpose: TokenPurpose) -> str:
    """Create a token and cancel the account's earlier ones for the same purpose."""
    db.execute(
        delete(EmailToken).where(
            EmailToken.account_id == account.id, EmailToken.purpose == purpose
        )
    )
    token = new_token()
    now = clock()
    db.add(
        EmailToken(
            account_id=account.id,
            purpose=purpose,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=now + LIFETIMES[purpose],
        )
    )
    return token


def use_token(db: Session, clock: Clock, token: str, purpose: TokenPurpose) -> Account:
    """Mark a token as used and return its account, locked. The caller commits."""
    matching = select(EmailToken).where(
        EmailToken.token_hash == hash_token(token), EmailToken.purpose == purpose
    )
    found = db.scalar(matching)
    if found is not None:
        # Lock the account, then look again: another request may have used or replaced the token.
        account = db.scalar(
            select(Account).where(Account.id == found.account_id).with_for_update()
        )
        found = db.scalar(matching.execution_options(populate_existing=True))

    if found is None or found.used_at is not None or clock() >= found.expires_at:
        # One message for every case, so it reveals nothing about the token.
        raise InvalidTokenError("This code is not valid or has expired. Request a new one.")
    found.used_at = clock()
    return account
