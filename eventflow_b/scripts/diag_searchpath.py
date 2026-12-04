import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import inspect, text

from app.core.config import settings
from app.db.base import Base
from app.db.session import engine

print("database_url:", settings.database_url)
print("pg_schema:", settings.pg_schema)

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with engine.connect() as conn:
    print("search_path:", conn.execute(text("show search_path")).scalar())
    print("current_schema:", conn.execute(text("select current_schema()")).scalar())
    rows = conn.execute(
        text(
            "select table_schema, table_name from information_schema.tables "
            "where table_name = 'users' order by table_schema"
        )
    ).fetchall()
    print("users tables:", rows)
    cols = conn.execute(
        text(
            "select table_schema, column_name from information_schema.columns "
            "where table_name = 'users' order by table_schema, ordinal_position"
        )
    ).fetchall()
    print("users columns:", cols)
