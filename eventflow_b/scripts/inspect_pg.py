"""Печать текущей схемы базы eventflow (PostgreSQL)."""

import pg8000.native as pg

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")

print("=== alembic_version ===")
print(c.run("select version_num from alembic_version"))

print("\n=== columns ===")
rows = c.run(
    """
    select table_name, column_name, data_type, is_nullable, column_default
    from information_schema.columns
    where table_schema = 'public'
    order by table_name, ordinal_position
    """
)
current = None
for table, column, dtype, nullable, default in rows:
    if table != current:
        print(f"\n[{table}]")
        current = table
    print(f"  {column} {dtype} null={nullable} default={default}")

print("\n=== indexes ===")
for r in c.run(
    """
    select tablename, indexname, indexdef
    from pg_indexes
    where schemaname = 'public'
    order by tablename, indexname
    """
):
    print(f"{r[0]}.{r[1]}: {r[2]}")

print("\n=== constraints ===")
for r in c.run(
    """
    select tc.table_name, tc.constraint_name, tc.constraint_type
    from information_schema.table_constraints tc
    where tc.table_schema = 'public'
    order by tc.table_name, tc.constraint_type, tc.constraint_name
    """
):
    print(f"{r[0]}: {r[1]} ({r[2]})")

print("\n=== row counts ===")
for t in ("users", "events", "rooms", "activities", "registrations", "waitlist_entries", "refresh_tokens"):
    try:
        print(t, c.run(f"select count(*) from {t}")[0][0])
    except Exception as e:  # noqa: BLE001
        print(t, "ERR", e)

c.close()
