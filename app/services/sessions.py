"""Logging in, staying logged in and logging out. See docs/adr/0003."""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, joinedload

from app.clock import Clock
from app.errors import EmailNotConfirmedError, InvalidCredentialsError
from app.models import Account, LoginSession
from app.services.passwords import hash_password, needs_rehash, verify_password
from app.services.rate_limits import count_or_refuse
from app.services.tokens import hash_token, new_token

MAX_AGE = timedelta(days=30)
MAX_IDLE = timedelta(days=7)
# Saves a database write on every request. A session can end this much early, which is harmless.
LAST_USED_PRECISION = timedelta(minutes=5)

FAILED_LOGINS = 10
FAILED_LOGINS_WINDOW = timedelta(minutes=15)


@dataclass(frozen=True)
class NewLogin:
    session: LoginSession
    token: str  # Goes into the cookie. Only its hash is saved, so it cannot be read again.


def verify_credentials(
    db: Session, clock: Clock, *, email: str, password: str, network_address: str
) -> Account | None:
    """Return the account, locked, or None if the address or password is wrong.

    The caller commits. Failures count towards the login limit, whatever the password is for.
    """
    # Counted as a failure before checking, and taken back on success. Counting afterwards would
    # let many simultaneous guesses all pass the limit.
    attempt = count_or_refuse(
        db,
        clock,
        action="login",
        key=f"{email} {network_address}",
        limit=FAILED_LOGINS,
        window=FAILED_LOGINS_WINDOW,
    )
    account = db.scalar(select(Account).where(Account.email == email))
    db.commit()  # Hashing is slow, so hold no lock while doing it.

    checked_hash = account.password_hash if account else None
    if not verify_password(checked_hash, password):
        return None

    account = db.scalar(
        select(Account)
        .where(Account.id == account.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if account is None or account.password_hash != checked_hash:
        return None  # The password was changed while we were checking the old one.
    db.delete(attempt)
    return account


def log_in(
    db: Session,
    clock: Clock,
    *,
    email: str,
    password: str,
    network_address: str,
    old_token: str | None = None,
) -> NewLogin:
    account = verify_credentials(
        db, clock, email=email, password=password, network_address=network_address
    )
    if account is None:
        raise InvalidCredentialsError("The email address or password is wrong.")
    if account.confirmed_at is None:
        db.commit()
        # Safe to reveal: the password was right.
        raise EmailNotConfirmedError("Confirm your email address before logging in.")
    if needs_rehash(account.password_hash):
        account.password_hash = hash_password(password)
    if old_token:
        # This browser is getting a new session, so its old one should not stay usable.
        db.execute(delete(LoginSession).where(LoginSession.token_hash == hash_token(old_token)))

    token = new_token()
    now = clock()
    session = LoginSession(
        account=account,
        token_hash=hash_token(token),
        csrf_token=new_token(),
        created_at=now,
        last_used_at=now,
    )
    db.add(session)
    db.commit()
    return NewLogin(session, token)


def find_session(db: Session, clock: Clock, token: str) -> LoginSession | None:
    """Return the session with its account, or None if it is unknown or has ended."""
    session = db.scalar(
        select(LoginSession)
        .where(LoginSession.token_hash == hash_token(token))
        .options(joinedload(LoginSession.account))
    )
    now = clock()
    if session is not None:
        if now >= session.created_at + MAX_AGE or now >= session.last_used_at + MAX_IDLE:
            session = None
        elif now >= session.last_used_at + LAST_USED_PRECISION:
            # A plain UPDATE, because it does not mind if the session was just deleted elsewhere.
            db.execute(
                update(LoginSession)
                .where(LoginSession.id == session.id)
                .values(last_used_at=now)
            )
    # Every request comes through here, so do not leave a transaction open for what follows.
    db.commit()
    return session


def end_all_sessions(db: Session, account: Account) -> None:
    """The caller commits. Lock the account first, so that no login can finish in between."""
    db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))


def log_out(db: Session, session: LoginSession) -> None:
    db.execute(delete(LoginSession).where(LoginSession.id == session.id))
    db.commit()
