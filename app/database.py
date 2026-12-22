from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session

from app.config import get_settings


def build_engine(url: str) -> Engine:
    # hide_parameters keeps answers and names out of database error messages, and so out of logs.
    engine = create_engine(url, hide_parameters=True)

    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(connection, _record):
            # SQLite ignores foreign keys unless asked, separately for every connection.
            connection.execute("PRAGMA foreign_keys = ON")

    return engine


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


def get_db() -> Iterator[Session]:
    # expire_on_commit=False lets a service read what it just saved without reopening a
    # transaction, so no connection is held during a slow LLM call.
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session
