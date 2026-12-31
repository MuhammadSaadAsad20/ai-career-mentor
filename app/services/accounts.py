"""Signing up, confirming an email address, resetting a password and deleting an account.

Whether an address has an account is private. Every function here that takes an address therefore
answers the same way for any address, and only the email that arrives differs.
"""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.clock import Clock
from app.config import get_settings
from app.emails import Email, QueueEmail
from app.errors import InvalidCredentialsError
from app.models import Account, Interview, TokenPurpose
from app.services.passwords import hash_password
from app.services.rate_limits import count_or_refuse
from app.services.sessions import end_all_sessions, verify_credentials
from app.services.tokens import issue_token, use_token

EMAILS_PER_ADDRESS = 3
# Higher, because a whole school or office can share one network address.
EMAILS_PER_NETWORK = 20
EMAILS_WINDOW = timedelta(hours=1)


def sign_up(
    db: Session,
    clock: Clock,
    queue_email: QueueEmail,
    *,
    name: str,
    email: str,
    password: str,
    network_address: str,
) -> None:
    _count_for_network(db, clock, network_address)
    # Hashing is slow, so do it before taking a lock, and for every address, so that the
    # response time does not reveal which ones have an account.
    password_hash = hash_password(password)
    account = _find_account_for_email(db, clock, email)

    if account is not None and account.confirmed_at is not None:
        db.commit()
        queue_email(_already_registered(email))
        return

    if account is None:
        account = Account(email=email)
        db.add(account)
    # Replace the details of an unconfirmed account. Otherwise a stranger could register
    # someone's address and keep a password that works once the real owner confirms it.
    account.name = name
    account.password_hash = password_hash
    account.created_at = clock()
    db.flush()
    _send_confirmation(db, clock, queue_email, account)


def resend_confirmation(
    db: Session, clock: Clock, queue_email: QueueEmail, *, email: str, network_address: str
) -> None:
    _count_for_network(db, clock, network_address)
    account = _find_account_for_email(db, clock, email)
    if account is not None and account.confirmed_at is None:
        _send_confirmation(db, clock, queue_email, account)
    else:
        db.commit()


def confirm_email(db: Session, clock: Clock, *, token: str) -> None:
    account = use_token(db, clock, token, TokenPurpose.CONFIRM_EMAIL)
    account.confirmed_at = clock()
    db.commit()


def request_password_reset(
    db: Session, clock: Clock, queue_email: QueueEmail, *, email: str, network_address: str
) -> None:
    _count_for_network(db, clock, network_address)
    account = _find_account_for_email(db, clock, email)
    if account is None:
        db.commit()
    elif account.confirmed_at is None:
        # Do not send a confirmation code instead. The password may be a stranger's, and the code
        # would make it work. Signing up again replaces it.
        db.commit()
        queue_email(_never_confirmed(email))
    else:
        token = issue_token(db, clock, account, TokenPurpose.RESET_PASSWORD)
        db.commit()
        queue_email(_password_reset(email, token))


def reset_password(db: Session, clock: Clock, *, token: str, password: str) -> None:
    # Hash only after checking the token, so that invented tokens cost us no work. This holds a
    # lock while hashing, but only on the account of somebody with a valid token.
    account = use_token(db, clock, token, TokenPurpose.RESET_PASSWORD)
    account.password_hash = hash_password(password)
    end_all_sessions(db, account)
    db.commit()


def delete_account(
    db: Session, clock: Clock, account: Account, *, password: str, network_address: str
) -> None:
    """Delete the account for good, with its interviews, sessions and codes.

    What its LLM calls cost is kept, without a link to the account.
    """
    verified = verify_credentials(
        db, clock, email=account.email, password=password, network_address=network_address
    )
    if verified is None:
        raise InvalidCredentialsError("The password is wrong.")
    # Interviews first, to take locks in the same order as everywhere else. See usage.lock_account.
    db.execute(delete(Interview).where(Interview.account_id == verified.id))
    db.execute(delete(Account).where(Account.id == verified.id))
    db.commit()


def _count_for_network(db: Session, clock: Clock, network_address: str) -> None:
    """Stop one visitor from sending emails to many different addresses.

    Commits at once, so that visitors who share a network do not wait for each other.
    """
    count_or_refuse(
        db,
        clock,
        action="email-network",
        key=network_address,
        limit=EMAILS_PER_NETWORK,
        window=EMAILS_WINDOW,
    )
    db.commit()


def _find_account_for_email(db: Session, clock: Clock, email: str) -> Account | None:
    """Count one email towards the address's limit, and lock its account if there is one.

    The count includes addresses without an account, so reaching the limit reveals nothing.
    """
    count_or_refuse(
        db,
        clock,
        action="email",
        key=email,
        limit=EMAILS_PER_ADDRESS,
        window=EMAILS_WINDOW,
    )
    return db.scalar(select(Account).where(Account.email == email).with_for_update())


def _send_confirmation(
    db: Session, clock: Clock, queue_email: QueueEmail, account: Account
) -> None:
    token = issue_token(db, clock, account, TokenPurpose.CONFIRM_EMAIL)
    # Commit first: the token must exist before anybody can receive it.
    db.commit()
    queue_email(_confirmation(account.email, token))


# The emails leave out the name. Anybody can type a stranger's address at sign-up, and a name
# such as "Win a prize at evil.example" would turn our email into their advert.


def _link(page: str, token: str) -> str:
    # After a #, because browsers never send that part to a server, so it stays out of logs.
    return f"{get_settings().app_url}/{page}#code={token}"


def _confirmation(to: str, token: str) -> Email:
    return Email(
        to=to,
        subject="Confirm your email address",
        body=f"""\
Someone used this address to sign up for AI Career Mentor.

If it was you, open this link to confirm your address:

{_link("confirm", token)}

You can also enter this code yourself:

{token}

It works once and expires in 24 hours.

If it was not you, ignore this email. Without the link or code, the account cannot be used.
""",
    )


def _password_reset(to: str, token: str) -> Email:
    return Email(
        to=to,
        subject="Reset your password",
        body=f"""\
Someone asked to reset the password of your AI Career Mentor account.

If it was you, open this link to choose a new password:

{_link("reset-password", token)}

You can also enter this code yourself:

{token}

It works once and expires in 1 hour. Using it logs you out on every device.

If it was not you, ignore this email. Your password has not changed.
""",
    )


def _never_confirmed(to: str) -> Email:
    return Email(
        to=to,
        subject="Sign up again to choose a password",
        body="""\
Someone asked to reset the password for this address at AI Career Mentor, but the address was
never confirmed, so there is no password to reset.

If it was you, sign up again with this address and choose a new password.

If it was not you, ignore this email. Nothing has changed.
""",
    )


def _already_registered(to: str) -> Email:
    return Email(
        to=to,
        subject="You already have an account",
        body="""\
Someone used this address to sign up for AI Career Mentor, but it already has an account.

If it was you, log in with your existing password, or reset it if you have forgotten it.

If it was not you, ignore this email. Nothing has changed.
""",
    )
