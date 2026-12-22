from fastapi import APIRouter

from app.routes.session import CurrentSession
from app.schemas import AccountOut, ErrorResponse

router = APIRouter(prefix="/account", tags=["accounts"])


@router.get("", response_model=AccountOut, responses={401: {"model": ErrorResponse}})
def get_account(session: CurrentSession):
    """The logged-in account, and the CSRF token to send as `X-CSRF-Token` with every change."""
    return AccountOut.from_session(session)
