import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# Importing the model modules registers their tables on Base.metadata.
from productivity_system.ai import catalog_cache as _ai_catalog_cache_models  # noqa: F401
from productivity_system.api_tokens import models as _api_token_models  # noqa: F401
from productivity_system.auth import models as _auth_models  # noqa: F401
from productivity_system.config import get_settings
from productivity_system.db import Base
from productivity_system.flashcards import models as _flashcard_models  # noqa: F401
from productivity_system.knowledge import models as _knowledge_models  # noqa: F401
from productivity_system.learning import models as _learning_models  # noqa: F401
from productivity_system.sprints import models as _sprint_models  # noqa: F401
from productivity_system.tickets import models as _ticket_models  # noqa: F401
from productivity_system.user_settings import models as _user_settings_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(_run_migrations_online())
