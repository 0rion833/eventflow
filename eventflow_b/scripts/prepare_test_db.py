"""Готовит тестовую базу PostgreSQL: чистая схема public в eventflow_test."""

import sys

import pg8000.native as pg

DB = "eventflow_test"

admin = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database="postgres")
exists = admin.run("select 1 from pg_database where datname = :name", name=DB)
if not exists:
    admin.run(f'CREATE DATABASE "{DB}"')
    print(f"created database {DB}")
else:
    print(f"database {DB} exists")
admin.close()

c = pg.Connection(user="postgres", password="postgres", host="127.0.0.1", port=45555, database=DB)
c.run("DROP SCHEMA IF EXISTS public CASCADE")
c.run("CREATE SCHEMA public")
tables = c.run("select tablename from pg_tables where schemaname = 'public' order by 1")
print("public tables now:", [t[0] for t in tables])
c.close()
