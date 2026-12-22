from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.emails import Email, EmailSender, QueueEmail, get_email_sender, send_or_log
from app.routes.dependencies import Db, Now
from app.schemas import EmailRequest, ErrorResponse, Message, SignUp, TokenRequest
from app.services import accounts as service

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
def sign_up(body: SignUp, db: Db, clock: Now, queue_email: Emails):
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
def resend_verification(body: EmailRequest, db: Db, clock: Now, queue_email: Emails):
    """Email another confirmation code, which cancels the earlier one.

    The response is the same if there is no account waiting for confirmation.
    """
    service.resend_confirmation(db, clock, queue_email, email=body.email)
    return Message(message="If this address is waiting for confirmation, an email is on its way.")
