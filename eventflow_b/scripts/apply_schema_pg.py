"""Применение sql/schema.sql к базе eventflow в отдельную схему eventflow_v2.

Старая схема (public, uuid-ключи) не затрагивается — создаётся новая схема,
куда накатывается наша DDL. Повторный запуск безопасен (DROP SCHEMA ... CASCADE).
"""

import re
import sys
from pathlib import Path

import pg8000.native as pg

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "eventflow_v2"
RECREATE = "--recreate" in sys.argv

sql_text = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")

conn = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")

if RECREATE:
    conn.run(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
conn.run(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
conn.run(f"SET search_path TO {SCHEMA}")

# убираем транзакционные обёртки и однострочные комментарии
body = "\n".join(line for line in sql_text.splitlines() if not line.strip().startswith("--"))
body = body.replace("BEGIN;", "").replace("COMMIT;", "")

statements = [s.strip() for s in body.split(";") if s.strip()]
created = 0
for stmt in statements:
    if not stmt:
        continue
    try:
        conn.run(stmt)
        created += 1
    except Exception as e:  # noqa: BLE001
        message = str(e)
        if "already exists" in message:
            continue
        raise

tables = conn.run(
    """
    select table_name from information_schema.tables
    where table_schema = :schema order by table_name
    """,
    schema=SCHEMA,
)
print(f"statements executed: {created}")
print(f"tables in {SCHEMA}: {[t[0] for t in tables]}")
print(f"users in {SCHEMA}: {conn.run('select count(*) from ' + SCHEMA + '.users')[0][0]}")

conn.close()