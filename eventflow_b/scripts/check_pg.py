import sys

import pg8000.native as pg

try:
    c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")
    print("connected:", c.run("select current_database()"))
    print("version:", c.run("select version()")[0][0][:60])
    print("tables:", c.run("select tablename from pg_tables where schemaname = 'public' order by 1"))
    c.close()
except Exception as e:  # noqa: BLE001
    print("ERR:", type(e).__name__, e)
    sys.exit(1)
