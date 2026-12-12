"""Подключение к БД: синхронный SQLAlchemy (просто и понятно для колледжа).

Поддерживает SQLite (по умолчанию) и PostgreSQL. Если задан PG_SCHEMA,
каждое соединение переключается в нужную схему через search_path.

Устойчивость под нагрузкой:
- SQLite переводится в WAL и получает busy_timeout: параллельные записи не
  валятся с «database is locked», а ждут освобождения блокировки.
- Для PostgreSQL задан пул и рециклинг соединений, чтобы сервер не «залипал»
  на мёртвых коннектах после простоя.
- sessionmaker создаётся один раз, а не на каждый запрос.
"""

import logging
import re
import ssl

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger("eventflow.db")

_is_sqlite = settings.database_url.startswith("sqlite")

_SQLITE_TIMEOUT_S = 30

_engine_kwargs: dict = {"pool_pre_ping": True}
if _is_sqlite:
    # check_same_thread=False: FastAPI выполняет запросы в разных потоках,
    # timeout — сколько ждать освобождения файловой блокировки.
    _connect_args = {"check_same_thread": False, "timeout": _SQLITE_TIMEOUT_S}
else:
    # pg8000 сам TLS не включает: для облачных баз (Neon и подобных) передаём контекст.
    _connect_args = {"ssl_context": ssl.create_default_context()} if settings.db_uses_ssl else {}
    _engine_kwargs.update(
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
    )

engine = create_engine(settings.sqlalchemy_url, connect_args=_connect_args, **_engine_kwargs)


if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, connection_record):  # noqa: ANN001
        """Настройки SQLite на каждое соединение.

        WAL — читатели не блокируют писателя; busy_timeout — ждать, а не падать;
        foreign_keys — включаем проверку связей (в SQLite она по умолчанию выкл).
        """
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            # Кэш страниц и mmap: чтения идут из памяти, а не с диска.
            cursor.execute("PRAGMA cache_size=-65536")       # ~64 МБ page cache
            cursor.execute("PRAGMA mmap_size=268435456")     # 256 МБ memory-map
            cursor.execute("PRAGMA temp_store=MEMORY")       # временные таблицы в RAM
        finally:
            cursor.close()


if not _is_sqlite and settings.pg_schema:
    # Имя схемы подставляется в SQL напрямую, поэтому пропускаем только
    # безопасный идентификатор — иначе это была бы SQL-инъекция из .env.
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", settings.pg_schema):
        raise RuntimeError(
            "PG_SCHEMA должен быть идентификатором: латиница, цифры и _, до 63 символов"
        )

    @event.listens_for(engine, "connect")
    def _set_search_path(dbapi_connection, connection_record):  # noqa: ANN001
        """Все запросы приложения работают в заданной схеме PostgreSQL."""
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute(f'SET search_path TO "{settings.pg_schema}", public')
        finally:
            cursor.close()


# Один фабричный объект на процесс: создавать sessionmaker в каждом запросе
# расточительно и мешает пулу соединений.
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    """Зависимость FastAPI: сессия на запрос.

    При исключении откатываем транзакцию, чтобы не оставлять «грязную»
    сессию и блокировки в БД.
    """
    db: Session = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
