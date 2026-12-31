from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


def build_engine(url: str) -> Engine:
    return create_engine(
        url,
        # Keeps answers and names out of database error messages, and so out of logs.
        hide_parameters=True,
        # Replaces connections that died while idle, for example when PostgreSQL restarted.
        pool_pre_ping=True,
        # PostgreSQL returns times in the connection's time zone. Always use UTC.
        # Give up on an unreachable server after five seconds, not after minutes.
        connect_args={"options": "-c timezone=UTC", "connect_timeout": 5},
    )


@lru_cache
def get_engine() -> Engine:
    return build_engine(get_settings().database_url)


def get_db() -> Iterator[Session]:
    # expire_on_commit=False lets a service read what it just saved without reopening a
    # transaction, so no connection is held during a slow LLM call.
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session
