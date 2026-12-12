"""Бенчмарк списка мероприятий: SQL-запросы на запрос и латентность.

Запуск из корня проекта:

    python tools/benchmark_events.py
    python tools/benchmark_events.py --events 300 --iterations 30

Скрипт создаёт отдельную БД `data/bench.db`, наполняет её мероприятиями,
активностями, записями и комментариями, затем измеряет GET /api/v1/events.
Рабочая база `data/eventflow.db` не затрагивается.
"""

import argparse
import os
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

parser = argparse.ArgumentParser()
parser.add_argument("--events", type=int, default=120, help="сколько мероприятий создать")
parser.add_argument("--iterations", type=int, default=20, help="замеров после прогрева")
args = parser.parse_args()

db_path = ROOT / "data" / "bench.db"
if db_path.exists():
    db_path.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"

import app.models  # noqa: E402,F401
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import Activity, Comment, Event, Registration, User  # noqa: E402
from sqlalchemy import event  # noqa: E402

Base.metadata.create_all(bind=engine)
db = SessionLocal()
org = User(
    username="org", email="org@bench.local", full_name="Org",
    password_hash=hash_password("x"), role="admin",
)
users = [
    User(
        username=f"u{i}", email=f"u{i}@bench.local", full_name=f"U{i}",
        password_hash=hash_password("x"), role="user",
    )
    for i in range(30)
]
db.add(org)
db.add_all(users)
db.commit()
db.refresh(org)
for user in users:
    db.refresh(user)

base = datetime(2030, 1, 1, 10, 0)
for i in range(args.events):
    item = Event(
        organizer_id=org.id,
        title=f"Мероприятие {i} по программированию",
        description="Описание",
        address=f"Казань, ул. Тестовая {i}",
        starts_at=base + timedelta(days=i),
        ends_at=base + timedelta(days=i, hours=8),
        is_published=True,
        is_private=False,
        scale="small",
    )
    db.add(item)
    db.flush()
    for j in range(3):
        activity = Activity(
            event_id=item.id,
            title=f"Активность {j}",
            starts_at=base + timedelta(days=i, hours=j),
            ends_at=base + timedelta(days=i, hours=j + 1),
            capacity=100,
        )
        db.add(activity)
        db.flush()
        for user in users[: 5 + j]:
            db.add(Registration(activity_id=activity.id, user_id=user.id, status="active"))
    db.add(Comment(event_id=item.id, user_id=org.id, text="ok"))
db.commit()
db.close()

from fastapi.testclient import TestClient  # noqa: E402
import app.main as main_app  # noqa: E402

counter = {"n": 0}


@event.listens_for(engine, "before_cursor_execute")
def _count(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
    counter["n"] += 1


with TestClient(main_app.app) as client:
    client.get("/api/v1/events?limit=200")  # прогрев
    counter["n"] = 0
    t0 = time.perf_counter()
    response = client.get("/api/v1/events?limit=200")
    first_ms = (time.perf_counter() - t0) * 1000
    queries = counter["n"]

    times = []
    for _ in range(args.iterations):
        t = time.perf_counter()
        client.get("/api/v1/events?limit=200")
        times.append((time.perf_counter() - t) * 1000)

print("status:", response.status_code, "items:", len(response.json()))
print("queries first:", queries)
print("first ms:", round(first_ms, 1))
print(
    "p50 ms:", round(statistics.median(times), 1),
    "| p95 ms:", round(sorted(times)[int(len(times) * 0.95) - 1], 1),
)
print("db:", db_path)
