"""Верификация исправлений аудита: каждый тест бьёт в конкретный фикс.

Проверяем на живом API и БД:
- B2: гонка на лимите мероприятия (атомарный пересчёт после вставки);
- B3: приватное событие не видно чужому организатору/участнику без токена;
- B5: CSRF в локальной админке (мутации с чужого Origin — 403);
- B6: rate-limit не обходится через X-Forwarded-For (без TRUST_PROXY_HEADERS);
- I1: access_token приватного события принимается заголовком X-Access-Token;
- B8: participants.csv использует DISTINCT, работает и не 500.
"""

import pytest
from fastapi.testclient import TestClient

START = "2026-12-01T09:00:00"
END = "2026-12-01T18:00:00"

PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
    "hKmMIQAAAABJRU5ErkJggg=="
)


def _event(client: TestClient, headers: dict, **kw) -> dict:
    body = {
        "title": kw.pop("title", "Событие"),
        "starts_at": kw.pop("starts_at", START),
        "ends_at": kw.pop("ends_at", END),
        "is_published": kw.pop("is_published", True),
    }
    body.update(kw)
    r = client.post("/api/v1/events", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _room(client: TestClient, headers: dict, event_id: int, capacity: int = 1) -> dict:
    r = client.post(
        f"/api/v1/events/{event_id}/rooms",
        headers=headers,
        json={"name": "Зал 1", "venue_type": "auditorium", "capacity": capacity},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _activity(client: TestClient, headers: dict, event_id: int, room_id: int, capacity: int = 1) -> dict:
    r = client.post(
        f"/api/v1/events/{event_id}/activities",
        headers=headers,
        json={
            "room_id": room_id,
            "title": "Активность",
            "starts_at": "2026-12-01T10:00:00",
            "ends_at": "2026-12-01T11:00:00",
            "capacity": capacity,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _participant(client: TestClient, email: str, username: str) -> dict:
    r = client.post(
        "/api/v1/auth/register/participant",
        json={"username": username, "email": email, "full_name": "Тест", "password": "secret12"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ── I1: токен приглашения через заголовок ──────────────────────────────────


def test_private_event_accepts_header_token(client, organizer):
    """Приватное событие открывается по X-Access-Token (не только query)."""
    ev = client.post(
        "/api/v1/events",
        headers=organizer,
        json={"title": "Приват", "starts_at": START, "ends_at": END, "is_private": True},
    )
    assert ev.status_code == 201
    eid = ev.json()["id"]
    token = client.get(f"/api/v1/events/{eid}/invite", headers=organizer).json()["access_token"]

    # по заголовку — доступ есть
    r = client.get(f"/api/v1/events/{eid}", headers={"X-Access-Token": token})
    assert r.status_code == 200, r.text

    # без токена (залогиненным, но не из команды) — 404
    other = _participant(client, "other1@mail.ru", "other1")
    assert client.get(f"/api/v1/events/{eid}", headers=other).status_code == 404

    # расписание через заголовок
    r2 = client.get(f"/api/v1/events/{eid}/schedule", headers={"X-Access-Token": token})
    assert r2.status_code == 200, r2.text


# ── B3: приватное событие не видно чужому организатору ─────────────────────


def test_private_event_hidden_from_other_admin(client, organizer):
    """Registered-админ (чужой) НЕ видит приватное событие по id (было: admin → True)."""
    ev = client.post(
        "/api/v1/events",
        headers=organizer,
        json={"title": "Приват", "starts_at": START, "ends_at": END, "is_private": True},
    )
    eid = ev.json()["id"]

    other = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Другой", "email": "other-org@mail.ru", "password": "secret12",
              "invite_code": "eventflow-admin-2026"},
    )
    other_h = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(f"/api/v1/events/{eid}", headers=other_h).status_code == 404
    assert client.get(f"/api/v1/events/{eid}/schedule", headers=other_h).status_code == 404
    assert client.get(f"/api/v1/events/{eid}/comments", headers=other_h).status_code == 404


# ── B2: гонка на лимите мероприятия ────────────────────────────────────────


def test_event_scale_limit_not_exceeded(client, organizer):
    """Атомарный пересчёт: лимит события (small=120) не превышается записью сверх него.

    120 активных записей вставляем напрямую в БД (без PBKDF2), затем 121-го
    участника шлём через API — фикс B2 должен вернуть 409 «Лимит мероприятия».
    """
    from app.db.session import SessionLocal
    from app.models import Registration, User

    event = _event(client, organizer, scale="small")
    room = client.post(
        f"/api/v1/events/{event['id']}/rooms",
        headers=organizer,
        json={"name": "Арена", "venue_type": "city", "capacity": 120},
    ).json()
    act = _activity(client, organizer, event["id"], room["id"], capacity=120)

    db = SessionLocal()
    try:
        for i in range(120):
            u = User(
                username=f"fill{i}",
                email=f"fill{i}@mail.ru",
                full_name="Заполнение",
                password_hash="x" * 40,
                role="user",
            )
            db.add(u)
            db.flush()
            db.add(Registration(activity_id=act["id"], user_id=u.id, status="active"))
        db.commit()
    finally:
        db.close()

    # 121-й участник через API: лимит события = 120 → 409, а не 201.
    h = _participant(client, "last-one@mail.ru", "lastone")
    r = client.post(f"/api/v1/activities/{act['id']}/registrations", headers=h)
    assert r.status_code == 409, r.text
    assert "лимит" in r.json()["detail"].lower()


# ── B5: CSRF-защита локальной админки ──────────────────────────────────────


def test_local_admin_rejects_foreign_origin(client, organizer, monkeypatch):
    """Мутирующий запрос в админку с чужого Origin — 403.

    Loopback-проверку выключаем (TestClient ходит как 'testclient'), но сам
    CSRF-фильтр по Origin остаётся включённым — проверяем именно его.
    """
    import app.local_admin as la

    # TestClient ходит с host 'testclient' — добавляем его в loopback-множество,
    # чтобы проверка IP пропускала, а CSRF-фильтр по Origin оставался активным.
    monkeypatch.setattr(la, "LOOPBACK", la.LOOPBACK | {"testclient"})

    u = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Вуз2", "email": "target-admin@mail.ru", "password": "secret12",
              "invite_code": "eventflow-admin-2026"},
    ).json()
    uid = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {u['access_token']}"}).json()["id"]

    with TestClient(la.app) as ac:
        # чужой Origin — 403
        r = ac.post(
            f"/api/users/{uid}/organizer-plus",
            json={"enabled": True},
            headers={"Origin": "http://evil.example.com"},
        )
        assert r.status_code == 403, r.text

        # свой Origin (localhost:12000) — проходит (без loopback no-op)
        r2 = ac.post(
            f"/api/users/{uid}/organizer-plus",
            json={"enabled": True},
            headers={"Origin": "http://127.0.0.1:12000"},
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["organizer_plus"] is True


# ── B6: rate-limit не обходится через X-Forwarded-For ──────────────────────


def test_rate_limit_ignores_spoofed_forwarded_for(client):
    """Подмена X-Forwarded-For НЕ должна обходить лимит (по умолчанию).

    Лимит login = 30/мин. Делаем 35 запросов со случайными X-Forwarded-For:
    если используется client.host (real), то 31-й получит 429.
    """
    from app.core.config import settings

    if settings.trust_proxy_headers:
        pytest.skip("TRUST_PROXY_HEADERS включён — тест про обход неактуален")

    statuses = []
    for i in range(35):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": f"nonexist{i}@mail.ru", "password": "x"},
            headers={"X-Forwarded-For": f"10.99.{i // 250}.{i % 250}"},
        )
        statuses.append(r.status_code)
    # минимум один 429 — подмена заголовка не сработала
    assert 429 in statuses, f"rate-limit обойдён через X-Forwarded-For: {statuses}"


# ── B8: participants.csv на DISTINCT ───────────────────────────────────────


def test_participants_csv_distinct_and_rights(client, organizer, participant):
    """CSV участников: DISTINCT (нет дублей за несколько активностей), права."""
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=50)
    a1 = _activity(client, organizer, event["id"], room["id"], capacity=50)
    a2 = client.post(
        f"/api/v1/events/{event['id']}/activities",
        headers=organizer,
        json={
            "room_id": room["id"],
            "title": "Ещё активность",
            "starts_at": "2026-12-01T12:00:00",
            "ends_at": "2026-12-01T13:00:00",
            "capacity": 50,
        },
    ).json()

    # один участник на две активности — в CSV должен быть один раз
    assert client.post(f"/api/v1/activities/{a1['id']}/registrations", headers=participant).status_code == 201
    assert client.post(f"/api/v1/activities/{a2['id']}/registrations", headers=participant).status_code == 201

    r = client.get(f"/api/v1/events/{event['id']}/participants.csv", headers=organizer)
    assert r.status_code == 200, r.text
    lines = [ln for ln in r.text.splitlines() if ln.strip()]
    assert len(lines) == 2, f"ожидали шапку + одного участника (DISTINCT), got {len(lines)}"

    # гость — 401, организатор другого события — 403
    assert client.get(f"/api/v1/events/{event['id']}/participants.csv").status_code == 401
    other = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Чужой", "email": "other-owner@mail.ru", "password": "secret12",
              "invite_code": "eventflow-admin-2026"},
    ).json()
    other_h = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"/api/v1/events/{event['id']}/participants.csv", headers=other_h).status_code == 403


# ── I3/N+1: activity_read_many единый набор полей ──────────────────────────


def test_activity_read_many_has_room_floor(client, organizer):
    from app.services.reg_service import activity_read_many

    event = _event(client, organizer)
    r = client.post(
        f"/api/v1/events/{event['id']}/rooms",
        headers=organizer,
        json={"name": "Зал 2", "venue_type": "auditorium", "capacity": 50, "floor": "3"},
    ).json()
    act = _activity(client, organizer, event["id"], r["id"], capacity=50)

    from app.db.session import SessionLocal
    from app.models import Activity

    db = SessionLocal()
    try:
        row = db.get(Activity, act["id"])
        items = activity_read_many(db, [row])
        assert "room_floor" in items[0], "activity_read_many должен отдавать room_floor"
        assert items[0]["room_floor"] == "3"
    finally:
        db.close()


# ── B10: data_uri убран из /me/qr ──────────────────────────────────────────


def test_my_qr_has_no_data_uri(client, organizer, participant):
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=10)
    act = _activity(client, organizer, event["id"], room["id"], capacity=10)
    assert client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant).status_code == 201
    qr = client.get(f"/api/v1/activities/{act['id']}/registrations/me/qr", headers=participant).json()
    assert "data_uri" not in qr
    assert qr["token"] and qr["png_url"] and qr["svg_url"]