import pg8000.native as pg

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="eventflow")

print("tables in eventflow_v2_migr:",
      [r[0] for r in c.run(
          "select table_name from information_schema.tables "
          "where table_schema = 'eventflow_v2_migr' order by 1")])
print("alembic rev:",
      c.run("select version_num from eventflow_v2_migr.alembic_version"))
print("public.users (старая схема) rows:",
      c.run("select count(*) from public.users")[0][0])
print("eventflow_v2 tables:",
      [r[0] for r in c.run(
          "select table_name from information_schema.tables "
          "where table_schema = 'eventflow_v2' order by 1")])
c.close()
