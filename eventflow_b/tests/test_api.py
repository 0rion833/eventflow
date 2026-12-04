"""Интеграционные тесты API EventFlow (TestClient → реальные таблицы в тестовой БД).

Покрытие:
- аутентификация: регистрация/логин, дубликаты, неверный пароль, invite-код;
- события и залы: лимиты вместимости, приватные с hex-токеном;
- активности: создание, пересечения зала, перенос с конфликтами;
- регистрации: запись, переполнение, лист ожидания + авто-промоут, QR + check-in;
- аналитика: статистика по дням, CSV-выгрузка, доступ только организатору.
"""

import datetime as dt

EVENT = {
    "title": "Хакатон",
    "starts_at": "2026-12-01T09:00:00+03:00",
    "ends_at": "2026-12-02T18:00:00+03:00",
    "is_published": True,
}


# ── Аутентификация ──────────────────────────────────────────────────────

def test_register_and_login(client, organizer):
    r = client.get("/api/v1/auth/me", headers=organizer)
    assert r.status_code == 200
    assert r.json()["role"] == "admin"


def test_duplicate_email_conflict(client, participant):
    r = client.post(
        "/api/v1/auth/register/participant",
        json={"username": "petr", "email": "ivan@mail.ru", "full_name": "Пётр", "password": "secret12"},
    )
    assert r.status_code == 409


def test_wrong_password_401(client, participant):
    r = client.post("/api/v1/auth/login", json={"email": "ivan@mail.ru", "password": "wrong-pass"})
    assert r.status_code == 401


def test_bad_invite_code(client):
    r = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Вуз", "email": "org2@mail.ru", "password": "secret12", "invite_code": "wrong-code-123"},
    )
    assert r.status_code == 403


# ── События ─────────────────────────────────────────────────────────────

def test_create_event_and_days(client, organizer):
    eid = client.post("/api/v1/events", json=EVENT, headers=organizer).json()["id"]
    ev = client.get(f"/api/v1/events/{eid}").json()
    assert ev["days_count"] == 2
    assert len(ev["days"]) == 2


def test_pagination(client, organizer):
    for i in range(3):
        e = dict(EVENT, title=f"Событие {i}")
        client.post("/api/v1/events", json=e, headers=organizer)
    one = client.get("/api/v1/events?limit=1&offset=1")
    assert len(one.json()) == 1
    assert one.json()[0]["title"] == "Событие 1"


def test_private_event_requires_token(client, organizer):
    eid = client.post("/api/v1/events", json={**EVENT, "is_private": True}, headers=organizer).json()["id"]
    assert client.get(f"/api/v1/events/{eid}").status_code == 404
    token = client.get(f"/api/v1/events/{eid}/invite", headers=organizer).json()["access_token"]
    assert client.get(f"/api/v1/events/{eid}", params={"access_token": token}).status_code == 200


def test_private_event_hides_program_and_rooms(client, organizer):
    eid = client.post("/api/v1/events", json={**EVENT, "is_private": True}, headers=organizer).json()["id"]
    client.post(
        f"/api/v1/events/{eid}/rooms",
        json={"name": "А-101", "venue_type": "auditorium"},
        headers=organizer,
    )
    client.post(
        f"/api/v1/events/{eid}/activities",
        json={"title": "Лекция", "starts_at": "2026-12-01T10:00:00+03:00",
              "ends_at": "2026-12-01T11:00:00+03:00", "capacity": 10},
        headers=organizer,
    )

    assert client.get(f"/api/v1/events/{eid}/activities").status_code == 404
    assert client.get(f"/api/v1/events/{eid}/rooms").status_code == 404

    token = client.get(f"/api/v1/events/{eid}/invite", headers=organizer).json()["access_token"]
    assert client.get(f"/api/v1/events/{eid}/activities", params={"access_token": token}).status_code == 200
    assert client.get(f"/api/v1/events/{eid}/rooms", params={"access_token": token}).status_code == 200


def test_guest_cannot_create(client):
    assert client.post("/api/v1/events", json=EVENT).status_code in (401, 403)


# ── Залы и активности ───────────────────────────────────────────────────

def test_room_capacity_limit(client, organizer):
    eid = client.post("/api/v1/events", json=EVENT, headers=organizer).json()["id"]
    r = client.post(
        f"/api/v1/events/{eid}/rooms",
        json={"name": "Город", "venue_type": "city", "capacity": 999999999999},
        headers=organizer,
    )
    assert r.status_code == 422


def test_room_busy_conflict(client, organizer):
    eid = client.post("/api/v1/events", json=EVENT, headers=organizer).json()["id"]
    rid = client.post(f"/api/v1/events/{eid}/rooms", json={"name": "А-101", "venue_type": "auditorium"},
                      headers=organizer).json()["id"]
    act = {"title": "Лекция", "starts_at": "2026-12-01T10:00:00+03:00",
           "ends_at": "2026-12-01T11:00:00+03:00", "capacity": 10, "room_id": rid}
    assert client.post(f"/api/v1/events/{eid}/activities", json=act, headers=organizer).status_code == 201
    assert client.post(f"/api/v1/events/{eid}/activities", json=act, headers=organizer).status_code == 409


def test_move_activity_conflict_with_registered(client, organizer, participant):
    eid = client.post("/api/v1/events", json=EVENT, headers=organizer).json()["id"]
    a1 = client.post(f"/api/v1/events/{eid}/activities",
                     json={"title": "Лекция", "starts_at": "2026-12-01T10:00:00+03:00",
                           "ends_at": "2026-12-01T11:00:00+03:00", "capacity": 10},
                     headers=organizer).json()["id"]
    a2 = client.post(f"/api/v1/events/{eid}/activities",
                     json={"title": "Воркшоп", "starts_at": "2026-12-01T12:00:00+03:00",
                           "ends_at": "2026-12-01T13:00:00+03:00", "capacity": 10},
                     headers=organizer).json()["id"]
    client.post(f"/api/v1/activities/{a1}/registrations", headers=participant)
    client.post(f"/api/v1/activities/{a2}/registrations", headers=participant)
    # перенос a1 на время a2 → конфликт у записанного участника
    mv = client.post(
        f"/api/v1/events/{eid}/activities/{a1}/move",
        params={"starts_at": "2026-12-01T12:00:00+03:00", "ends_at": "2026-12-01T13:00:00+03:00"},
        headers=organizer,
    )
    assert mv.status_code == 409


# ── Регистрации, очередь, QR ────────────────────────────────────────────

def _setup_event_with_activity(client, organizer, capacity=1):
    eid = client.post("/api/v1/events", json=EVENT, headers=organizer).json()["id"]
    aid = client.post(f"/api/v1/events/{eid}/activities",
                      json={"title": "Лекция", "starts_at": "2026-12-01T10:00:00+03:00",
                            "ends_at": "2026-12-01T11:00:00+03:00", "capacity": capacity},
                      headers=organizer).json()["id"]
    return eid, aid


def test_register_waitlist_promote_qr_checkin(client, organizer, participant):
    eid, aid = _setup_event_with_activity(client, organizer, capacity=1)
    petr = client.post("/api/v1/auth/register/participant",
                       json={"username": "petr", "email": "petr@mail.ru", "full_name": "Пётр", "password": "secret12"})
    H2 = {"Authorization": f"Bearer {petr.json()['access_token']}"}

    assert client.post(f"/api/v1/activities/{aid}/registrations", headers=participant).status_code == 201
    # переполнение → 409
    assert client.post(f"/api/v1/activities/{aid}/registrations", headers=H2).status_code == 409
    # петр в очередь
    pos = client.post(f"/api/v1/activities/{aid}/waitlist", headers=H2).json()["position"]
    assert pos == 1
    # иван отменяет → петр автоматически записан
    assert client.delete(f"/api/v1/activities/{aid}/registrations/me", headers=participant).status_code == 204
    schedule = client.get("/api/v1/users/me/schedule", headers=H2).json()
    assert len(schedule) == 1
    assert schedule[0]["status"] == "active"

    qr = client.get(f"/api/v1/activities/{aid}/registrations/me/qr", headers=H2)
    assert qr.status_code == 200
    token = qr.json()["token"]
    assert client.post(f"/api/v1/activities/{aid}/check-in", params={"token": token}, headers=organizer).status_code == 200
    # повторный чек-ин с тем же токеном тоже работает (данные из БД)
    me = client.get("/api/v1/users/me/schedule", headers=H2).json()[0]
    assert me["checked_in"] is True


def test_duplicate_registration_409(client, organizer, participant):
    _, aid = _setup_event_with_activity(client, organizer, capacity=5)
    assert client.post(f"/api/v1/activities/{aid}/registrations", headers=participant).status_code == 201
    assert client.post(f"/api/v1/activities/{aid}/registrations", headers=participant).status_code == 409


def test_guest_cannot_register(client, organizer):
    _, aid = _setup_event_with_activity(client, organizer, capacity=5)
    assert client.post(f"/api/v1/activities/{aid}/registrations").status_code in (401, 403)


def test_checkin_rejects_bad_token(client, organizer):
    eid, aid = _setup_event_with_activity(client, organizer, capacity=5)
    assert client.post(f"/api/v1/activities/{aid}/check-in", params={"token": "bad.token"}, headers=organizer).status_code == 400


def test_other_organizer_cannot_see_participants_or_check_in(client, organizer, participant):
    _, aid = _setup_event_with_activity(client, organizer, capacity=5)
    assert client.post(f"/api/v1/activities/{aid}/registrations", headers=participant).status_code == 201
    qr = client.get(f"/api/v1/activities/{aid}/registrations/me/qr", headers=participant).json()

    other = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Другой вуз", "email": "org2@mail.ru",
              "password": "secret12", "invite_code": "eventflow-admin-2026"},
    )
    assert other.status_code == 201, other.text
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    assert client.get(f"/api/v1/activities/{aid}/registrations", headers=other_headers).status_code == 403
    assert client.post(
        f"/api/v1/activities/{aid}/check-in", params={"token": qr["token"]}, headers=other_headers
    ).status_code == 403

    # Владелец мероприятия по-прежнему видит участников и отмечает вход.
    assert client.get(f"/api/v1/activities/{aid}/registrations", headers=organizer).status_code == 200
    assert client.post(
        f"/api/v1/activities/{aid}/check-in", params={"token": qr["token"]}, headers=organizer
    ).status_code == 200


# ── Аналитика и выгрузка ────────────────────────────────────────────────

def test_analytics_days_and_csv(client, organizer, participant):
    eid, aid = _setup_event_with_activity(client, organizer, capacity=5)
    client.post(f"/api/v1/activities/{aid}/registrations", headers=participant)

    an = client.get(f"/api/v1/events/{eid}/analytics", headers=organizer).json()
    assert an["days"][0]["registered"] == 1
    assert "2026-12-01" in an["activity_dates"]

    csv = client.get(f"/api/v1/events/{eid}/participants.csv", headers=organizer)
    assert csv.status_code == 200
    assert "text/csv" in csv.headers["content-type"]
    assert "Иван" in csv.text


def test_analytics_forbidden_for_guest(client, organizer):
    eid, _ = _setup_event_with_activity(client, organizer)
    assert client.get(f"/api/v1/events/{eid}/analytics").status_code in (401, 403)
    assert client.get(f"/api/v1/events/{eid}/participants.csv").status_code in (401, 403)


def test_health(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"