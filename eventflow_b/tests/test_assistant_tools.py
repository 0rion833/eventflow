"""Тесты Assistant Tools API: токены ИИ, RBAC, поиск, создание, приватность.

Проверяем:
- без токена/с битым токеном — 401;
- токен participant НЕ может создать мероприятие (403), поиск — может;
- токен organizer может и искать, и создавать;
- поиск по названию и городу («программирование в казани»);
- в ответе ИИ нет персональных данных пользователей (email/username/пароли);
- приватные мероприятия не попадают в поиск.
"""

API = "/api/v1"

from app.core.config import settings  # noqa: E402
from app.services import assistant_service  # noqa: E402


def _assistant_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _token(client, role: str) -> str:
    r = client.get(f"{API}/assistant/token", params={"role": role})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _create_public_event(client, organizer, title="Лекция по FastAPI", address="Казань, ул. Баумана 1", **kw):
    payload = {
        "title": title,
        "starts_at": "2030-05-01T10:00:00Z",
        "ends_at": "2030-05-01T12:00:00Z",
        "is_published": True,
        "address": address,
        **kw,
    }
    r = client.post(f"{API}/events", headers=organizer, json=payload)
    assert r.status_code == 201, r.text
    return r.json()


# ── Защита: токены ──────────────────────────────────────────────────────

def test_assistant_requires_token(client, participant):
    r = client.post(f"{API}/assistant/events/search", json={"query": "программирование"})
    assert r.status_code == 401


def test_assistant_rejects_bad_token(client):
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "программирование"},
        headers=_assistant_headers("not-a-token"),
    )
    assert r.status_code == 401


def test_user_token_does_not_work_for_assistant(client, participant):
    """Обычный пользовательский JWT не должен открывать assistant-API."""
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "программирование"},
        headers=participant,
    )
    assert r.status_code == 401


# ── Роли и scope ────────────────────────────────────────────────────────

def test_token_roles_give_expected_scopes(client):
    org = _token(client, "organizer")
    part = _token(client, "participant")
    r = client.get(f"{API}/assistant/me", headers=_assistant_headers(org))
    assert r.status_code == 200
    assert r.json()["role"] == "organizer"
    assert r.json()["can_write"] is True

    r = client.get(f"{API}/assistant/me", headers=_assistant_headers(part))
    assert r.status_code == 200
    assert r.json()["can_write"] is False


def test_participant_cannot_create_event(client, participant):
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events",
        json={
            "title": "Попытка организатора",
            "starts_at": "2030-06-01T10:00:00Z",
            "ends_at": "2030-06-01T12:00:00Z",
        },
        headers=_assistant_headers(token),
    )
    assert r.status_code == 403


def test_organizer_can_create_event(client, organizer):
    token = _token(client, "organizer")
    r = client.post(
        f"{API}/assistant/events",
        json={
            "title": "ИИ-конференция",
            "description": "Создано через assistant API",
            "address": "Казань, ул. Кремлёвская 1",
            "starts_at": "2030-07-01T10:00:00Z",
            "ends_at": "2030-07-01T18:00:00Z",
            "is_published": True,
            "scale": "small",
        },
        headers=_assistant_headers(token),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["title"] == "ИИ-конференция"
    assert body["url"].startswith("/#/event/")


# ── Поиск ───────────────────────────────────────────────────────────────

def test_search_by_title_finds_event(client, participant, organizer):
    _create_public_event(client, organizer, title="Хакатон по программированию")
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "программирование"},
        headers=_assistant_headers(token),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] >= 1
    titles = [i["title"] for i in body["items"]]
    assert any("программированию" in t for t in titles)


def test_search_by_city_finds_event(client, participant, organizer):
    _create_public_event(client, organizer, title="Фестиваль", address="Казань, ул. Пушкина 10")
    _create_public_event(client, organizer, title="Другое", address="Москва, Ленинский 2")
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "фестиваль в казани"},
        headers=_assistant_headers(token),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    titles = [i["title"] for i in body["items"]]
    # Должен найти казаньский фестиваль, а не московское другое.
    assert any(t == "Фестиваль" and i["city"] and "казань" in (i["city"] or "").lower()
               for t, i in zip(titles, body["items"]))


def test_private_events_are_not_searched(client, participant, organizer):
    _create_public_event(client, organizer, title="Публичное", address="Казань, ул. 1")
    r = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Секретная встреча",
            "starts_at": "2030-08-01T10:00:00Z",
            "ends_at": "2030-08-01T12:00:00Z",
            "is_private": True,
            "is_published": False,
        },
    )
    assert r.status_code == 201
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "секретная"},
        headers=_assistant_headers(token),
    )
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_search_does_not_leak_personal_data(client, participant, organizer):
    _create_public_event(client, organizer, title="Открытый день", address="Казань, ул. 2")
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "день"},
        headers=_assistant_headers(token),
    )
    assert r.status_code == 200
    # Схема AssistantEventItem не содержит ни email/username/паролей; проверим
    # и сырой JSON: в ответе не должно быть ключей-подсказок персональных данных.
    raw = r.text.lower()
    assert "email" not in raw
    assert "password" not in raw
    assert "username" not in raw


def test_search_limits(client, participant, organizer):
    for i in range(3):
        _create_public_event(client, organizer, title=f"Мероприятие {i}", address="Казань, ул. X")
    token = _token(client, "participant")
    r = client.post(
        f"{API}/assistant/events/search",
        json={"query": "мероприятие", "limit": 2},
        headers=_assistant_headers(token),
    )
    assert r.status_code == 200
    assert len(r.json()["items"]) <= 2

# ── Выдача и отзыв токенов ──────────────────────────────────────────────

def test_token_requires_admin_key_when_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "assistant_admin_key", "top-secret")
    r = client.get(f"{API}/assistant/token", params={"role": "participant"})
    assert r.status_code == 401
    r = client.get(
        f"{API}/assistant/token",
        params={"role": "participant"},
        headers={"X-Assistant-Admin-Key": "top-secret"},
    )
    assert r.status_code == 200


def test_token_rate_limit(client):
    for _ in range(5):
        assert client.get(f"{API}/assistant/token", params={"role": "participant"}).status_code == 200
    assert client.get(f"{API}/assistant/token", params={"role": "participant"}).status_code == 429


def test_revoke_single_token_by_jti(client):
    issued = client.get(f"{API}/assistant/token", params={"role": "participant"}).json()
    token, jti = issued["token"], issued["jti"]
    assert jti
    assert client.get(f"{API}/assistant/me", headers=_assistant_headers(token)).status_code == 200
    rv = client.post(f"{API}/assistant/revoke", json={"jti": jti})
    assert rv.status_code == 200
    assert client.get(f"{API}/assistant/me", headers=_assistant_headers(token)).status_code == 401
    assistant_service.reset_revocations()


def test_revoke_all_tokens(client):
    token = _token(client, "participant")
    assert client.post(f"{API}/assistant/revoke", json={}).status_code == 200
    assert client.get(f"{API}/assistant/me", headers=_assistant_headers(token)).status_code == 401
    assistant_service.reset_revocations()


def test_token_version_bump_invalidates_all(client, monkeypatch):
    token = _token(client, "participant")
    monkeypatch.setattr(
        settings, "assistant_token_version", settings.assistant_token_version + 1
    )
    assert client.get(f"{API}/assistant/me", headers=_assistant_headers(token)).status_code == 401
