from fastapi import APIRouter, Request, Response, status

from app.routes.dependencies import Db, Now
from app.routes.session import CurrentSession, clear_session_cookie, network_address
from app.schemas import AccountDelete, AccountOut, ErrorResponse
from app.services import accounts as service

router = APIRouter(
    prefix="/account", tags=["accounts"], responses={401: {"model": ErrorResponse}}
)


@router.get("", response_model=AccountOut)
def get_account(session: CurrentSession):
    """The logged-in account, and the CSRF token to send as `X-CSRF-Token` with every change."""
    return AccountOut.from_session(session)


@router.delete(
    "", status_code=status.HTTP_204_NO_CONTENT, responses={429: {"model": ErrorResponse}}
)
def delete_account(
    body: AccountDelete,
    session: CurrentSession,
    request: Request,
    response: Response,
    db: Db,
    clock: Now,
):
    """Delete the account and all its interviews for good, after checking the password."""
    service.delete_account(
        db,
        clock,
        session.account,
        password=body.password.get_secret_value(),
        network_address=network_address(request),
    )
    clear_session_cookie(request, response)
