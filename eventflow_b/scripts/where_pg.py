import pg8000.native as pg

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")

print("schemas:", [r[0] for r in c.run(
    "select nspname from pg_namespace where nspname not like 'pg_%' and nspname <> 'information_schema' order by 1")])

print("\ntables by schema:")
for r in c.run(
        "select table_schema, table_name from information_schema.tables "
        "where table_schema not in ('pg_catalog','information_schema') "
        "order by table_schema, table_name"):
    print(" ", r[0], "->", r[1])

print("\nusers columns by schema:")
for r in c.run(
        "select table_schema, column_name, data_type from information_schema.columns "
        "where table_name = 'users' and table_schema not in ('pg_catalog','information_schema') "
        "order by table_schema, ordinal_position"):
    print(" ", r[0], r[1], r[2])
c.close()
