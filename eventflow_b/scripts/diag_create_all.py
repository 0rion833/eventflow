import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import text

from app.db.base import Base
from app.db.session import engine

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

with engine.connect() as conn:
    print("after create_all:", conn.execute(text(
        "select count(*) from information_schema.tables where table_schema='public'")).scalar())
    print("users exists:", conn.execute(text(
        "select to_regclass('users')")).scalar())

# новое соединение из пула (как в фикстуре -> app)
with engine.connect() as conn2:
    print("second conn users:", conn2.execute(text("select to_regclass('users')")).scalar())
