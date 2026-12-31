from fastapi import APIRouter

from app.config import get_settings
from app.schemas import SiteOut

router = APIRouter(prefix="/site", tags=["site"])


@router.get("", response_model=SiteOut)
def get_site():
    """What differs between copies of this website. Needs no login."""
    return SiteOut(contact_email=get_settings().contact_email or None)
