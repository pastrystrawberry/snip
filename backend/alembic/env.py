
"""Configure Alembic against the application's SQLAlchemy metadata and URL.

This module imports model metadata and the environment-derived database URL so
revision commands can compare or migrate the real schema; migration execution
is an operator action and is not triggered by FastAPI startup.
"""

from logging.config import fileConfig
from pathlib import Path
import sys
from app.messaging.email_models import EmailJob
from sqlalchemy import engine_from_config, pool
from alembic import context

# Locate backend directory
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# Import database configuration
from app.database import Base, DATABASE_URL

# Import all models
from app.models import (
    Tenant,
    User,
    URL,
    AuthSession,
    OAuthAccount,
)

# Alembic configuration
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata for autogenerate
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Render migration SQL from configured metadata without opening a DB connection."""
    url = DATABASE_URL.render_as_string(hide_password=False)

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect with a null pool and apply revisions inside Alembic's transaction."""
    configuration = config.get_section(
        config.config_ini_section
    ) or {}

    configuration["sqlalchemy.url"] = DATABASE_URL.render_as_string(
        hide_password=False
    )

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
