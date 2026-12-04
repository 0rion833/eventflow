"""Alembic env.py — миграции БД EventFlow."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.db.base import Base
from app.models import (  # noqa: F401 — регистрирует модели в metadata
    Activity,
    AdminAuditLog,
    Comment,
    Event,
    EventBlock,
    Reaction,
    Registration,
    Room,
    User,
    WaitlistEntry,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", settings.database_url)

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


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # PostgreSQL: миграции идут в заданную схему (PG_SCHEMA), не в public.
        # Важно: после SET закрываем неявную транзакцию, иначе Alembic считает
        # её внешней и не коммитит DDL (миграции «проходят», но откатываются).
        if settings.pg_schema:
            connection.exec_driver_sql(f'SET search_path TO "{settings.pg_schema}", public')
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=settings.pg_schema or None,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()