"""Перенос данных из SQLite EventFlow в PostgreSQL.

Запуск из каталога eventflow_b:

    set DATABASE_URL=postgresql://user:pass@host/db?sslmode=require
    python scripts/migrate_sqlite_to_pg.py --dry-run
    python scripts/migrate_sqlite_to_pg.py

Скрипт копирует строки в порядке зависимостей, сохраняя исходные id,
и выравнивает последовательности PostgreSQL после вставки.
"""

import argparse
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sqlalchemy as sa  # noqa: E402
from sqlalchemy import Boolean, DateTime, Integer  # noqa: E402

from app.core.config import settings  # noqa: E402

DEFAULT_SQLITE = ROOT / "data" / "eventflow.db"

# Порядок вставки: сначала то, на что ссылаются внешние ключи.
ORDER = [
    "users",
    "events",
    "rooms",
    "event_blocks",
    "activities",
    "teams",
    "team_members",
    "event_staff",
    "registrations",
    "waitlist_entries",
    "comments",
    "reactions",
    "admin_audit_log",
]


def coerce(value, column):
    """Приводит значение из SQLite к типу колонки PostgreSQL."""
    if value is None:
        return None
    if isinstance(column.type, Boolean):
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "t", "yes", "on"}
        return bool(int(value))
    if isinstance(column.type, DateTime):
        if isinstance(value, datetime):
            return value
        text = str(value).strip().replace("T", " ")
        if text.endswith("Z"):
            text = text[:-1]
        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        return datetime.fromisoformat(text)
    if isinstance(column.type, Integer) and isinstance(value, int):
        return value
    return value


def make_engine():
    import ssl

    connect_args = (
        {"ssl_context": ssl.create_default_context()} if settings.db_uses_ssl else {}
    )
    return sa.create_engine(settings.sqlalchemy_url, connect_args=connect_args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", default=str(DEFAULT_SQLITE), help="путь к файлу SQLite")
    parser.add_argument("--dry-run", action="store_true", help="только сравнить схемы и счётчики")
    args = parser.parse_args()

    if not os.environ.get("DATABASE_URL"):
        print("DATABASE_URL не задан — укажите строку подключения к PostgreSQL")
        return 2

    sqlite_path = Path(args.sqlite)
    if not sqlite_path.exists():
        print(f"файл не найден: {sqlite_path}")
        return 2

    lite = sqlite3.connect(sqlite_path)
    lite.row_factory = sqlite3.Row
    engine = make_engine()
    meta = sa.MetaData()
    problems = []

    with engine.connect() as conn:
        inspector = sa.inspect(conn)
        existing = set(inspector.get_table_names())
        for name in ORDER:
            if name not in existing:
                problems.append(f"нет таблицы {name} в PostgreSQL — выполните alembic upgrade head")
        if problems:
            print("\n".join(problems))
            return 3

        meta.reflect(bind=conn, only=ORDER)

        for name in ORDER:
            sqlite_cols = [row[1] for row in lite.execute(f'PRAGMA table_info("{name}")')]
            pg_cols = [col["name"] for col in inspector.get_columns(name)]
            count = lite.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            notes = ""
            missing = [c for c in sqlite_cols if c not in pg_cols]
            extra = [c for c in pg_cols if c not in sqlite_cols]
            if missing:
                notes += f" | в PostgreSQL нет колонок: {missing}"
            if extra:
                notes += f" | в SQLite нет колонок: {extra}"
            print(f"{name}: строк в SQLite={count}{notes}")

        if args.dry_run:
            print("\nDRY RUN — данные не записаны")
            return 0

        rows_by_table = {
            name: lite.execute(f'SELECT * FROM "{name}"').fetchall() for name in ORDER
        }

        with engine.begin() as tx:
            for name in ORDER:
                table = meta.tables[name]
                rows = rows_by_table[name]
                if not rows:
                    continue
                payload = [
                    {
                        col.name: coerce(row[col.name], col)
                        for col in table.columns
                        if col.name in row.keys()
                    }
                    for row in rows
                ]
                tx.execute(table.insert(), payload)
                print(f"{name}: вставлено {len(payload)}")

            for name in ORDER:
                table = meta.tables[name]
                pk = list(table.primary_key.columns)
                if len(pk) != 1 or not isinstance(pk[0].type, Integer):
                    continue
                column = pk[0].name
                sequence = tx.exec_driver_sql(
                    "SELECT pg_get_serial_sequence(%s, %s)", (name, column)
                ).scalar()
                if not sequence:
                    continue
                tx.exec_driver_sql(
                    f'SELECT setval(%s, COALESCE((SELECT MAX("{column}") FROM "{name}"), 1), true)',
                    (sequence,),
                )
                print(f"{name}: последовательность {column} выровнена")

    print("\nГотово")
    return 0


if __name__ == "__main__":
    sys.exit(main())
