"""Alembic environment configuration."""
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# Alembic config object — provides access to the .ini file values.
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import metadata from models when they exist (T2/T3 add them).
try:
    from backend.models.base import Base  # noqa: F401

    target_metadata = Base.metadata
except ImportError:
    target_metadata = None


def _db_url() -> str:
    import os
    from dotenv import load_dotenv

    load_dotenv()
    return os.environ.get(
        "DATABASE_URL",
        "postgresql://jobnavigator:password@db:5432/jobnavigator",
    )


def run_migrations_offline() -> None:
    """Run migrations in offline mode (no DB connection required)."""
    url = _db_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations with a live DB connection."""
    cfg = config.get_section(config.config_ini_section) or {}
    cfg["sqlalchemy.url"] = _db_url()
    connectable = engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
