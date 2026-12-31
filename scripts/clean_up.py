"""Remove old unconfirmed accounts, sessions, codes and attempts: python scripts/clean_up.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session

from app.clock import utc_now
from app.database import get_engine
from app.services.cleanup import clean_up

with Session(get_engine()) as db:
    for kind, count in clean_up(db, utc_now).items():
        print(f"Removed {count} {kind}.")
