import pg8000.native as pg

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")

print("=== schemas ===")
print([r[0] for r in c.run(
    "select nspname from pg_namespace where nspname not like 'pg_%' "
    "and nspname <> 'information_schema' order by 1")])

print("\n=== public tables + row counts ===")
tables = [r[0] for r in c.run(
    "select tablename from pg_tables where schemaname = 'public' order by 1")]
print("tables:", tables)
for t in tables:
    try:
        n = c.run(f"select count(*) from public.{t}")[0][0]
        print(f"  public.{t}: {n} rows")
    except Exception as e:  # noqa: BLE001
        print(f"  public.{t}: ERR {e}")

print("\n=== eventflow_v2_test tables ===")
print([r[0] for r in c.run(
    "select tablename from pg_tables where schemaname = 'eventflow_v2_test' order by 1")])
c.close()
