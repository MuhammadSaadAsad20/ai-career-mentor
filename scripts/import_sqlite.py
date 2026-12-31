"""Copy the interviews from the old SQLite database into your account, once:

python scripts/import_sqlite.py career_mentor.db you@example.com
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm import Session

from app.database import get_engine
from app.services.sqlite_import import ImportRefused, import_interviews

parser = argparse.ArgumentParser(description="Import the interviews from the old SQLite database.")
parser.add_argument("file", type=Path, help="the SQLite database, which is only read")
parser.add_argument("email", help="the address of the confirmed account that will own them")
arguments = parser.parse_args()

try:
    with Session(get_engine()) as db:
        counts = import_interviews(db, arguments.file, arguments.email)
except ImportRefused as exc:
    sys.exit(str(exc))
for table, count in counts.items():
    print(f"Imported {count} {table}.")
print("Every record in PostgreSQL matches the original.")
