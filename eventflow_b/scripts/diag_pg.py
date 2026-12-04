from pathlib import Path
import sqlite3

import pg8000.native as pg

ROOT = Path(__file__).resolve().parent.parent

db = ROOT / "data" / "eventflow.db"
print("sqlite exists:", db.exists())
if db.exists():
    con = sqlite3.connect(db)
    try:
        print("sqlite alembic:", con.execute("select version_num from alembic_version").fetchall())
        print("sqlite tables:", [r[0] for r in con.execute(
            "select name from sqlite_master where type='table' order by 1")])
    except Exception as e:  # noqa: BLE001
        print("sqlite err:", e)
    finally:
        con.close()

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")
print("\npg tables (all schemas):")
for r in c.run("select schemaname, tablename from pg_tables where schemaname not like 'pg_%' order by 1,2"):
    print(" ", r[0], r[1])
c.close()
