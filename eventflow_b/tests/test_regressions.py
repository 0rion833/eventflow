"""Регрессионные тесты: запись, отмена, лист ожидания.

Здесь зафиксированы баги, которые раньше заканчивались ошибкой 500:
- повторная запись после отмены (UNIQUE(activity_id, user_id) + INSERT);
- промоушен из листа ожидания для участника с отменённой записью;
- превышение вместимости при параллельных запросах.
"""

from fastapi.testclient import TestClient

START = "2026-12-01T09:00:00"
END = "2026-12-01T18:00:00"


def _event(client: TestClient, headers: dict) -> dict:
    r = client.post(
        "/api/v1/events",
        headers=headers,
        json={
            "title": "Событие для регрессий",
            "starts_at": START,
            "ends_at": END,
            "is_published": True,
        },
    )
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


def _new_participant(client: TestClient, email: str, username: str) -> dict:
    r = client.post(
        "/api/v1/auth/register/participant",
        json={"username": username, "email": email, "full_name": "Тест", "password": "secret12"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_can_register_again_after_cancel(client, organizer, participant):
    """Раньше: отменил → повторная запись падала на UNIQUE → 500."""
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=1)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=1)
    url = f"/api/v1/activities/{activity['id']}/registrations"

    first = client.post(url, headers=participant)
    assert first.status_code == 201, first.text

    cancelled = client.delete(f"{url}/me", headers=participant)
    assert cancelled.status_code == 204

    again = client.post(url, headers=participant)
    assert again.status_code == 201, again.text
    assert again.json()["activity"]["registered_count"] == 1


def test_capacity_is_not_exceeded(client, organizer, participant):
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=1)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=1)
    url = f"/api/v1/activities/{activity['id']}/registrations"

    assert client.post(url, headers=participant).status_code == 201

    other = _new_participant(client, "petr@mail.ru", "petr")
    second = client.post(url, headers=other)
    assert second.status_code == 409
    assert "мест" in second.json()["detail"].lower()


def test_waitlist_promotes_after_cancel(client, organizer, participant):
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=1)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=1)
    url = f"/api/v1/activities/{activity['id']}/registrations"

    assert client.post(url, headers=participant).status_code == 201

    waiting = _new_participant(client, "waiting@mail.ru", "waiting")
    queued = client.post(f"/api/v1/activities/{activity['id']}/waitlist", headers=waiting)
    assert queued.status_code == 201
    assert queued.json()["position"] == 1

    assert client.delete(f"{url}/me", headers=participant).status_code == 204

    schedule = client.get("/api/v1/users/me/schedule", headers=waiting)
    assert schedule.status_code == 200
    ids = [entry["activity"]["id"] for entry in schedule.json()]
    assert activity["id"] in ids, "первый из очереди должен получить освободившееся место"


def test_waitlist_rejects_when_seats_available(client, organizer, participant):
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=10)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=10)

    r = client.post(f"/api/v1/activities/{activity['id']}/waitlist", headers=participant)
    assert r.status_code == 409
    assert "свободные места" in r.json()["detail"]


def test_guest_cannot_register(client, organizer):
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=10)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=10)

    r = client.post(f"/api/v1/activities/{activity['id']}/registrations")
    assert r.status_code == 401


def test_organizer_cannot_register_on_own_event(client, organizer):
    """Организатор — управляет, участник — записывается. Роли не смешиваются."""
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=10)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=10)
    url = f"/api/v1/activities/{activity['id']}/registrations"

    r = client.post(url, headers=organizer)
    assert r.status_code == 403
    assert "организатор" in r.json()["detail"].lower()

    w = client.post(f"/api/v1/activities/{activity['id']}/waitlist", headers=organizer)
    assert w.status_code == 403


def test_other_admin_cannot_register(client, organizer, participant):
    """Организатор не записывается ни на какие мероприятия — только создаёт/управляет.

    Раньше другой админ мог записаться на чужое событие как участник. По новому
    правилу role=admin вообще лишён записи: иначе организатор числился бы
    участником чужих мероприятий.
    """
    event = _event(client, organizer)
    room = _room(client, organizer, event["id"], capacity=10)
    activity = _activity(client, organizer, event["id"], room["id"], capacity=10)

    other = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Другой Вуз", "email": "other-admin@mail.ru", "password": "secret12"},
    )
    assert other.status_code == 201
    headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    r = client.post(f"/api/v1/activities/{activity['id']}/registrations", headers=headers)
    assert r.status_code == 403
    assert "организатор" in r.json()["detail"].lower()


def test_profile_save_keeps_uploaded_avatar(client):
    """Загруженный аватар (/static/uploads/avatars/...) не должен сбрасываться
    при сохранении профиля.

    Раньше PATCH /me с относительным URL аватара проходил через _clean_url,
    который пропускал только http(s) и data:image → возвращал None → аватар стирался.
    """
    # минимальный валидный PNG (1×1)
    png_b64 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
        "hKmMIQAAAABJRU5ErkJggg=="
    )
    ups = client.post(
        "/api/v1/auth/register/participant",
        json={"username": "avinit", "email": "avatar-init@mail.ru", "full_name": "Аватар Тест", "password": "secret12"},
    )
    assert ups.status_code == 201
    headers = {"Authorization": f"Bearer {ups.json()['access_token']}"}

    up = client.post("/api/v1/auth/me/avatar", headers=headers, json={"data": f"data:image/png;base64,{png_b64}"})
    assert up.status_code == 200, up.text
    avatar_url = up.json()["avatar_url"]
    assert avatar_url and avatar_url.startswith("/static/uploads/avatars/")

    saved = client.patch("/api/v1/auth/me", headers=headers, json={"full_name": "Новое Имя", "avatar_url": avatar_url})
    assert saved.status_code == 200, saved.text
    assert saved.json()["avatar_url"] == avatar_url, "аватар не должен сбрасываться при сохранении профиля"

    cleared = client.patch("/api/v1/auth/me", headers=headers, json={"avatar_url": ""})
    assert cleared.status_code == 200
    assert cleared.json()["avatar_url"] is None, "явная очистка аватара должна работать"
