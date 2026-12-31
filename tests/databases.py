"""Temporary PostgreSQL databases for tests.

Tests never use the development database. They connect to the server, create a database with a
random name ending in "_test", and drop it afterwards.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError

from app.models import Base

ROOT = Path(__file__).resolve().parent.parent

SERVER_URL = make_url(
    os.environ.get("TEST_POSTGRES_URL")
    or "postgresql+psycopg://career_mentor:career_mentor@127.0.0.1:5432/postgres"
)


def require_test_database(url: str) -> None:
    """The last guard before a test changes or empties a database."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"Refusing to run tests on {name!r}: its name does not end in _test.")


@contextmanager
def temporary_database() -> Iterator[str]:
    name = f"career_mentor_{uuid4().hex[:12]}_test"
    # CREATE DATABASE cannot run inside a transaction.
    server = create_engine(
        SERVER_URL, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 5}
    )
    try:
        with server.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError:
        pytest.exit("Tests need PostgreSQL. Start it with: docker compose up -d --wait", 1)

    try:
        yield SERVER_URL.set(database=name).render_as_string(hide_password=False)
    finally:
        with server.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        server.dispose()


def migrate(url: str, revision: str) -> None:
    require_test_database(url)
    config = Config(ROOT / "alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, revision)


def empty(engine: Engine) -> None:
    require_test_database(engine.url.render_as_string())
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
