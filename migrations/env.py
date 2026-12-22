from logging.config import fileConfig

from alembic import context

from app.config import get_settings
from app.database import build_engine
from app.models import Base

config = context.config

# Tests pass their own URL, so they can never reach the development database.
url = config.attributes.get("database_url") or get_settings().database_url

if "database_url" not in config.attributes:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

if context.is_offline_mode():
    raise SystemExit("Offline mode is not supported: the migrations read existing data.")

engine = build_engine(url)

# PostgreSQL runs schema changes inside the transaction, so a migration that fails half way is
# rolled back completely.
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()

engine.dispose()
