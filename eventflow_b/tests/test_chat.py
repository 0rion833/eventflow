"""Тесты ИИ-помощника: доступ, роли, контекст, JSON-контракт, лимиты.

Внешний провайдер не вызывается: `ask_model` подменяется фейком, поэтому
тесты детерминированные и не зависят от сети. Отдельно проверяется, что
без настроенной модели чат отвечает офлайн по данным БД.
"""

import asyncio

import pytest

from app.core.config import settings
from app.schemas.chat import AssistantAnswer, ChatAction
from app.services import chat_service
from app.services.chat_service import ModelResult, parse_answer

API = "/api/v1"


# ── Разбор ответа модели ────────────────────────────────────────────────

def test_parse_answer_plain_json():
    parsed = parse_answer('{"answer": "Привет", "actions": [], "out_of_scope": false}')
    assert parsed is not None
    assert parsed.answer == "Привет"
    assert parsed.actions == []


def test_parse_answer_with_code_fence_and_noise():
    raw = 'Вот ответ:\n```json\n{"answer": "Есть 3 события"}\n```'
    parsed = parse_answer(raw)
    assert parsed is not None
    assert parsed.answer == "Есть 3 события"


def test_parse_answer_drops_unknown_actions():
    raw = '{"answer": "ок", "actions": [{"kind": "drop_database"}, {"kind": "open_event", "event_id": 5}]}'
    parsed = parse_answer(raw)
    assert parsed is not None
    assert [a.kind for a in parsed.actions] == ["open_event"]
    assert parsed.actions[0].event_id == 5


def test_parse_answer_rejects_garbage():
    assert parse_answer("просто текст без JSON") is None
    assert parse_answer("") is None
    assert parse_answer('{"actions": []}') is None  # нет answer


# ── Доступ ──────────────────────────────────────────────────────────────

def test_chat_requires_auth(client):
    assert client.post(f"{API}/chat/ask", json={"message": "привет"}).status_code == 401
    assert client.get(f"{API}/chat/history").status_code == 401
    assert client.get(f"{API}/chat/status").status_code == 401


def test_status_reports_fallback_without_model(client, participant):
    settings.ai_base_url = ""
    settings.ai_model = ""
    r = client.get(f"{API}/chat/status", headers=participant)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "fallback"
    assert body["enabled"] is False
    assert body["role"] == "user"
    assert body["suggestions"]


def test_status_for_organizer_has_own_suggestions(client, organizer):
    r = client.get(f"{API}/chat/status", headers=organizer)
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    assert any("план дня" in s for s in r.json()["suggestions"])


# ── Офлайн-ответ по данным БД ───────────────────────────────────────────

def test_fallback_answer_uses_real_events(client, organizer, participant):
    created = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Лекция по FastAPI",
            "starts_at": "2030-05-01T10:00:00Z",
            "ends_at": "2030-05-01T12:00:00Z",
            "is_published": True,
        },
    )
    assert created.status_code == 201, created.text

    r = client.post(f"{API}/chat/ask", headers=participant, json={"message": "Какие есть мероприятия?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "fallback"
    assert "Лекция по FastAPI" in body["answer"]
    assert body["role"] == "user"
    assert body["thread_id"]


def test_chat_history_roundtrip(client, participant):
    client.post(f"{API}/chat/ask", headers=participant, json={"message": "Привет"})
    r = client.get(f"{API}/chat/history", headers=participant)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]


def test_history_is_private_per_user(client, participant, organizer):
    client.post(f"{API}/chat/ask", headers=participant, json={"message": "мой вопрос"})
    r = client.get(f"{API}/chat/history", headers=organizer)
    assert r.status_code == 200
    assert r.json()["messages"] == []


def test_clear_history(client, participant):
    client.post(f"{API}/chat/ask", headers=participant, json={"message": "вопрос"})
    assert client.delete(f"{API}/chat/history", headers=participant).status_code == 204
    assert client.get(f"{API}/chat/history", headers=participant).json()["total"] == 0


def test_save_false_keeps_history_empty(client, participant):
    client.post(f"{API}/chat/ask", headers=participant, json={"message": "приватно", "save": False})
    assert client.get(f"{API}/chat/history", headers=participant).json()["total"] == 0


# ── Доступ к мероприятию как контексту ──────────────────────────────────

def test_foreign_private_event_is_404(client, organizer, participant):
    created = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Закрытая встреча",
            "starts_at": "2030-06-01T10:00:00Z",
            "ends_at": "2030-06-01T12:00:00Z",
            "is_private": True,
            "is_published": False,
        },
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]

    r = client.post(
        f"{API}/chat/ask", headers=participant, json={"message": "что там?", "event_id": event_id}
    )
    assert r.status_code == 404


def test_own_event_context_is_used(client, organizer):
    created = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Хакатон",
            "starts_at": "2030-07-01T10:00:00Z",
            "ends_at": "2030-07-02T18:00:00Z",
            "is_published": True,
        },
    )
    event_id = created.json()["id"]
    r = client.post(
        f"{API}/chat/ask", headers=organizer, json={"message": "Что по программе?", "event_id": event_id}
    )
    assert r.status_code == 200, r.text
    assert "Хакатон" in r.json()["answer"]


# ── Модель подключена ───────────────────────────────────────────────────

@pytest.fixture()
def fake_model(monkeypatch):
    """Подменить обращение к провайдеру: сеть в тестах не нужна."""
    settings.ai_base_url = "http://127.0.0.1:11434/v1"
    settings.ai_model = "test-model"

    async def _fake(messages):
        assert messages[0]["role"] == "system"
        assert any(m["role"] == "user" for m in messages)
        return ModelResult(
            answer=AssistantAnswer(
                answer="Ответ модели",
                actions=[ChatAction(kind="open_program", label="Программа")],
            ),
            source="model",
        )

    monkeypatch.setattr(chat_service, "ask_model", _fake)
    yield
    settings.ai_base_url = ""
    settings.ai_model = ""


def test_model_answer_is_returned(client, participant, fake_model):
    r = client.post(f"{API}/chat/ask", headers=participant, json={"message": "Что есть?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "model"
    assert body["answer"] == "Ответ модели"
    assert body["actions"][0]["kind"] == "open_program"
    assert body["model"] == "test-model"


def test_model_failure_falls_back(client, participant, monkeypatch):
    settings.ai_base_url = "http://127.0.0.1:11434/v1"
    settings.ai_model = "test-model"

    async def _broken(messages):
        return ModelResult(answer=None, source="fallback", error="timeout")

    monkeypatch.setattr(chat_service, "ask_model", _broken)
    try:
        r = client.post(f"{API}/chat/ask", headers=participant, json={"message": "Что есть?"})
        assert r.status_code == 200
        assert r.json()["source"] == "fallback"
    finally:
        settings.ai_base_url = ""
        settings.ai_model = ""


def test_ask_model_without_config_does_not_call_network(monkeypatch):
    settings.ai_base_url = ""
    settings.ai_model = ""

    def _boom(*args, **kwargs):
        raise AssertionError("сеть не должна вызываться без настроенной модели")

    monkeypatch.setattr(chat_service.httpx, "AsyncClient", _boom)
    result = asyncio.run(chat_service.ask_model([{"role": "user", "content": "hi"}]))
    assert result.source == "fallback"
    assert result.error == "model_not_configured"


# ── Лимиты ──────────────────────────────────────────────────────────────

def test_minute_limit_returns_429(client, participant, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_chat_per_minute", 2)
    assert client.post(f"{API}/chat/ask", headers=participant, json={"message": "1"}).status_code == 200
    assert client.post(f"{API}/chat/ask", headers=participant, json={"message": "2"}).status_code == 200
    r = client.post(f"{API}/chat/ask", headers=participant, json={"message": "3"})
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "60"


def test_daily_limit_returns_429(client, participant, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_requests_per_user", 1)
    assert client.post(f"{API}/chat/ask", headers=participant, json={"message": "1"}).status_code == 200
    r = client.post(f"{API}/chat/ask", headers=participant, json={"message": "2"})
    assert r.status_code == 429


def test_limits_endpoint(client, participant):
    client.post(f"{API}/chat/ask", headers=participant, json={"message": "1"})
    r = client.get(f"{API}/chat/limits", headers=participant)
    assert r.status_code == 200
    assert r.json()["used_today"] == 1


def test_blank_message_is_422(client, participant):
    assert client.post(f"{API}/chat/ask", headers=participant, json={"message": "   "}).status_code == 422


# ── Потоковый ответ (SSE) ───────────────────────────────────────────────

def test_stream_requires_auth(client):
    assert client.post(f"{API}/chat/stream", json={"message": "привет"}).status_code == 401


def test_stream_fallback_events(client, participant):
    r = client.post(f"{API}/chat/stream", headers=participant, json={"message": "Что есть?"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    assert "event: meta" in r.text
    assert "event: done" in r.text
    assert '"source": "fallback"' in r.text


def test_stream_saves_history(client, participant):
    r = client.post(f"{API}/chat/stream", headers=participant, json={"message": "привет"})
    assert r.status_code == 200
    history = client.get(f"{API}/chat/history", headers=participant).json()
    assert history["total"] == 2
    assert [m["role"] for m in history["messages"]] == ["user", "assistant"]
