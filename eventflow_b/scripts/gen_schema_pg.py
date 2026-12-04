"""Генерация sql/schema.sql из моделей (диалект PostgreSQL).

Запуск:  .venv\\Scripts\\python.exe scripts/gen_schema_pg.py
Файл sql/schema.sql — эталонная DDL-схема EventFlow для PostgreSQL:
её можно накатить вручную (psql) или использовать для ревью.
"""

import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.base import Base  # noqa: E402
from app.models import (  # noqa: F401,E402 — регистрирует все модели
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

dialect = postgresql.dialect()
lines: list[str] = []

header = """-- EventFlow — схема PostgreSQL (генерируется из моделей SQLAlchemy)
-- Применение:  psql "host=127.0.0.1 port=45555 user=postgres dbname=eventflow" -f sql/schema.sql
-- Или в отдельную схему:  SET search_path TO eventflow_v2;  и выполнить этот файл.
--
-- Важно: id здесь integer (SERIAL), а НЕ uuid. Если в базе уже есть старая
-- схема с uuid-ключами, накатывайте это в отдельную схему eventflow_v2,
-- чтобы не смешивать типы и не потерять данные.

BEGIN;
"""
lines.append(header)

for table in Base.metadata.sorted_tables:
    lines.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";\n")
    for index in table.indexes:
        lines.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";\n")

lines.append("COMMIT;\n")

out = ROOT / "sql" / "schema.sql"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines), encoding="utf-8")
print(f"written: {out} ({out.stat().st_size} bytes), tables={len(Base.metadata.sorted_tables)}")
