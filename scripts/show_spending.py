"""Show this month's OpenAI spending and the cap: python scripts/show_spending.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session

from app.clock import utc_now
from app.config import get_settings
from app.database import get_engine
from app.services.usage import spent_this_month

with Session(get_engine()) as db:
    spent = spent_this_month(db, utc_now)
cap = get_settings().monthly_spending_cap_usd
print(f"OpenAI spending in {utc_now():%B %Y} (UTC): ${spent:.4f} of ${cap:.2f}")
if spent >= cap:
    print("The cap is reached, so nobody can start an interview until next month.")
