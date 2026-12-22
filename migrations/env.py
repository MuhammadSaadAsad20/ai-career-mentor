from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, event

from app.config import get_settings
from app.models import Base

config = context.config

# Tests pass their own URL, so they can never reach the real database.
url = config.attributes.get("database_url") or get_settings().database_url

if "database_url" not in config.attributes:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported: the migrations read existing data.")

# Not app.database.build_engine: SQLite rebuilds a table to change it, and foreign keys must be
# off while it does.
engine = create_engine(url, hide_parameters=True)

if engine.dialect.name == "sqlite":
    # By default Python's sqlite3 module runs schema changes outside the transaction. Taking
    # over BEGIN means that a migration that fails half way is rolled back completely.
    @event.listens_for(engine, "connect")
    def disable_implicit_begin(connection, _record):
        connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")

with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=True,
        transactional_ddl=True,
    )
    with context.begin_transaction():
        context.run_migrations()

engine.dispose()
