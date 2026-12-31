from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status

from app.emails import Email, EmailSender, QueueEmail, get_email_sender, send_or_log
from app.routes.dependencies import Db, Now
from app.routes.session import (
    CurrentSession,
    clear_session_cookie,
    network_address,
    session_token,
    set_session_cookie,
)
from app.schemas import (
    AccountOut,
    EmailRequest,
    ErrorResponse,
    LogIn,
    Message,
    PasswordReset,
    SignUp,
    TokenRequest,
)
from app.services import accounts as service
from app.services import sessions

router = APIRouter(
    prefix="/auth",
    tags=["accounts"],
    responses={403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)

RATE_LIMITED = {429: {"model": ErrorResponse}}


def get_email_queue(
    background: BackgroundTasks, sender: Annotated[EmailSender, Depends(get_email_sender)]
) -> QueueEmail:
    """Emails go out after the response, so its timing does not reveal whether one was sent."""

    def queue(email: Email) -> None:
        background.add_task(send_or_log, sender, email)

    return queue


Emails = Annotated[QueueEmail, Depends(get_email_queue)]


@router.post(
    "/signup",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    responses=RATE_LIMITED,
)
def sign_up(body: SignUp, request: Request, db: Db, clock: Now, queue_email: Emails):
    """Create an account and email a confirmation code.

    The response is the same if the address already has an account.
    """
    service.sign_up(
        db,
        clock,
        queue_email,
        name=body.name,
        email=body.email,
        password=body.password.get_secret_value(),
        network_address=network_address(request),
    )
    return Message(message="Check your email to continue.")


@router.post("/verify-email", response_model=Message, responses={400: {"model": ErrorResponse}})
def verify_email(body: TokenRequest, db: Db, clock: Now):
    """Confirm an email address with the code from the email."""
    service.confirm_email(db, clock, token=body.token.get_secret_value())
    return Message(message="Your email address is confirmed.")


@router.post(
    "/resend-verification",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    responses=RATE_LIMITED,
)
def resend_verification(
    body: EmailRequest, request: Request, db: Db, clock: Now, queue_email: Emails
):
    """Email another confirmation code, which cancels the earlier one.

    The response is the same if there is no account waiting for confirmation.
    """
    service.resend_confirmation(
        db, clock, queue_email, email=body.email, network_address=network_address(request)
    )
    return Message(message="If this address is waiting for confirmation, an email is on its way.")


@router.post(
    "/forgot-password",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    responses=RATE_LIMITED,
)
def forgot_password(
    body: EmailRequest, request: Request, db: Db, clock: Now, queue_email: Emails
):
    """Email a code for choosing a new password, which cancels the earlier one.

    The response is the same if the address has no account.
    """
    service.request_password_reset(
        db, clock, queue_email, email=body.email, network_address=network_address(request)
    )
    return Message(message="If this address has an account, an email is on its way.")


@router.post("/reset-password", response_model=Message, responses={400: {"model": ErrorResponse}})
def reset_password(body: PasswordReset, db: Db, clock: Now):
    """Choose a new password with the code from the email. This logs out every device."""
    service.reset_password(
        db,
        clock,
        token=body.token.get_secret_value(),
        password=body.password.get_secret_value(),
    )
    return Message(message="Your password is changed. Log in with the new one.")


@router.post(
    "/login",
    response_model=AccountOut,
    responses={401: {"model": ErrorResponse}} | RATE_LIMITED,
)
def log_in(body: LogIn, request: Request, response: Response, db: Db, clock: Now):
    """Start a session, kept in a cookie. Returns the same as `GET /account`."""
    login = sessions.log_in(
        db,
        clock,
        email=body.email,
        password=body.password.get_secret_value(),
        network_address=network_address(request),
        old_token=session_token(request),
    )
    set_session_cookie(request, response, login.token)
    return AccountOut.from_session(login.session)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {"model": ErrorResponse}},
)
def log_out(session: CurrentSession, request: Request, response: Response, db: Db):
    """End this browser's session. Other devices stay logged in."""
    sessions.log_out(db, session)
    clear_session_cookie(request, response)
