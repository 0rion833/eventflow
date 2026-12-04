"""Конфигурация pytest: каждому тесту — чистая БД (drop_all + create_all).

ВАЖНО: тесты пересоздают таблицы, поэтому по умолчанию используют ОТДЕЛЬНЫЙ
файл data/test_eventflow.db, а не рабочую демо-базу data/eventflow.db.
Раньше они делали drop_all по рабочей базе и стирали демо-данные.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Должно стоять ДО импорта app.core.config: настройки кэшируются.
_TEST_DB = Path(__file__).resolve().parent.parent / "data" / "test_eventflow.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TEST_DB}")

from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401 — регистрирует все таблицы в Base.metadata
from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402


def _guard_database() -> None:
    """Тесты пересоздают таблицы — никогда не запускаем их по боевой базе.

    SQLite-файл проекта безопасен (это локальная демо-база), а для PostgreSQL
    требуем, чтобы имя базы содержало `test`: иначе drop_all снёс бы данные.
    """
    url = settings.database_url
    if url.startswith("sqlite"):
        return
    if "test" not in url.rsplit("/", 1)[-1].lower():
        pytest.exit(
            f"Отказ: {url} не похожа на тестовую базу. "
            "Задайте, например, DATABASE_URL=.../eventflow_test",
            returncode=2,
        )


def _reset_database() -> None:
    """Чистое состояние перед каждым тестом.

    SQLite: пересоздаём файл-схему (дёшево и полно).
    PostgreSQL: DDL-пересоздание внутри пула периодически даёт
    «relation does not exist», поэтому создаём таблицы один раз (create_all
    идемпотентен) и очищаем данные TRUNCATE ... RESTART IDENTITY CASCADE.
    """
    if settings.database_url.startswith("sqlite"):
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        return

    Base.metadata.create_all(bind=engine)
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.exec_driver_sql(f"TRUNCATE {names} CASCADE")


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Сбросить счётчики ограничителя частоты между тестами.

    Счётчики живут в памяти процесса и считаются по IP: все тесты идут с
    адреса «testclient», поэтому без сброса фикстуры упирались бы в 429.
    """
    from app.core import ratelimit

    ratelimit.reset()
    yield
    ratelimit.reset()


@pytest.fixture()
def client():
    _guard_database()
    _reset_database()
    with TestClient(__import__("app.main", fromlist=["app"]).app) as c:
        yield c


@pytest.fixture()
def organizer(client):
    r = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Вуз", "email": "org@mail.ru", "password": "secret12",
              "invite_code": "eventflow-admin-2026"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def participant(client, email="ivan@mail.ru", username="ivan"):
    r = client.post(
        "/api/v1/auth/register/participant",
        json={"username": username, "email": email, "full_name": "Иван", "password": "secret12"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def sign_in(client, email, password="secret12"):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    """Закрыть соединение и убрать временную тестовую БД."""
    try:
        from app.db.session import engine

        engine.dispose()
    except Exception:
        pass
    try:
        _TEST_DB.unlink()
    except OSError:
        pass