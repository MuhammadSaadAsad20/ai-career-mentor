"""Copy the interviews from the old SQLite database into PostgreSQL, once."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Account, Answer, Evaluation, Interview, Question

# The last version of the schema that used SQLite.
SQLITE_REVISION = "0002"

# Parents first, because the others refer to them.
TABLES = [model.__table__ for model in (Interview, Question, Answer, Evaluation)]


class ImportRefused(Exception):
    pass


def import_interviews(db: Session, path: Path, email: str) -> dict[str, int]:
    """Give every interview in the SQLite file to the account. Return the records per table.

    Everything is one transaction, so any problem leaves PostgreSQL as it was.
    """
    old = read_sqlite(path)
    try:
        # Nobody can create an interview until this ends, so the numbers stay free.
        db.execute(text("LOCK TABLE interviews IN SHARE ROW EXCLUSIVE MODE"))
        if db.scalar(select(func.count()).select_from(Interview)):
            raise ImportRefused("PostgreSQL already contains interviews. Nothing was imported.")
        account = db.scalar(select(Account).where(Account.email == email.strip().lower()))
        if account is None or account.confirmed_at is None:
            raise ImportRefused(
                "There is no confirmed account with this email address. Sign up and confirm it "
                "first. Nothing was imported."
            )
        for interview in old["interviews"]:
            interview["account_id"] = account.id

        for table in TABLES:
            if old[table.name]:
                db.execute(insert(table), old[table.name])
        for table in TABLES:
            copied = db.execute(select(table).order_by(table.c.id)).mappings()
            if [dict(row) for row in copied] != old[table.name]:
                raise ImportRefused(
                    f"The copied {table.name} differ from the originals. Nothing was imported."
                )
        # Last, because PostgreSQL does not undo changes to its counters.
        for table in TABLES:
            _continue_numbering(db, table.name)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Not the whole error, which contains the record.
        raise ImportRefused(
            f"PostgreSQL refused a record ({type(exc.orig).__name__}). Nothing was imported."
        ) from None
    except BaseException:
        db.rollback()
        raise
    return {name: len(rows) for name, rows in old.items()}


def read_sqlite(path: Path) -> dict[str, list[dict]]:
    if not path.is_file():
        raise ImportRefused(f"There is no file at {path}.")
    uri = f"{path.resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as sqlite:
            sqlite.row_factory = sqlite3.Row
            sqlite.execute("BEGIN")  # Read every table as it was at one moment.
            revision = sqlite.execute("SELECT version_num FROM alembic_version").fetchone()
            if revision is None or revision[0] != SQLITE_REVISION:
                raise ImportRefused(f"The SQLite database is not at revision {SQLITE_REVISION}.")
            return {table.name: _read_table(sqlite, table) for table in TABLES}
    except sqlite3.Error as exc:
        raise ImportRefused(f"The SQLite database cannot be read: {exc}.") from exc


def _read_table(sqlite: sqlite3.Connection, table) -> list[dict]:
    rows = [dict(row) for row in sqlite.execute(f"SELECT * FROM {table.name} ORDER BY id")]
    for row in rows:
        # SQLite has no types for these three, so it stores them as text and numbers.
        if table.name == "interviews":
            row["created_at"] = datetime.fromisoformat(row["created_at"]).replace(
                tzinfo=timezone.utc
            )
        elif table.name == "questions":
            row["skipped"] = bool(row["skipped"])
        elif table.name == "evaluations":
            row["strengths"] = json.loads(row["strengths"])
            row["improvements"] = json.loads(row["improvements"])
    return rows


def _continue_numbering(db: Session, table: str) -> None:
    """Make new records start after the highest imported number, but never go backwards."""
    db.execute(
        text(
            f"SELECT setval(s.name, GREATEST(t.highest, {table}_id_seq.last_value)) "
            f"FROM (SELECT pg_get_serial_sequence('{table}', 'id') AS name) s, "
            f"(SELECT max(id) AS highest FROM {table}) t, {table}_id_seq "
            "WHERE t.highest IS NOT NULL"
        )
    )
