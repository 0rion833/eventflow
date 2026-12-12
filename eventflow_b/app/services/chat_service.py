"""ИИ-помощник EventFlow: промпты, вызов модели, офлайн-ответ.

Архитектура:
- `build_prompt` — системная инструкция + контекст из БД (см. chat_context);
- `ask_model` — асинхронный HTTP-запрос к OpenAI-совместимому провайдеру
  (локальная Ollama/LM Studio или облако) с JSON-контрактом ответа;
- `fallback_answer` — детерминированный ответ по данным БД, когда модель
  не настроена, недоступна или ответила мусором.

Ограничения:
- один переиспользуемый `httpx.AsyncClient` (не создаётся на каждый запрос —
  это экономит сокеты и время при вызове модели), закрывается при shutdown;
- контекст никогда не содержит секретов: `chat_context` собирает только
- публичную информацию, а ниже есть защита от раскрытия `.env` и т.п.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.chat import ACTION_KINDS, AssistantAnswer, ChatAction

logger = logging.getLogger("eventflow.chat")

# Переиспользуемый клиент для всех запросов к провайдеру. Клиент привязан к
# event loop, поэтому храним по одному на loop (в проде он один, в тестах —
# несколько asyncio.run). Таймаут задаём один раз; `verify` берём из настроек.
_clients: dict[int, httpx.AsyncClient] = {}


def get_client() -> httpx.AsyncClient:
    """Ленивый AsyncClient к провайдеру ИИ для текущего event loop."""
    loop = asyncio.get_running_loop()
    key = id(loop)
    client = _clients.get(key)
    if client is None:
        timeout = httpx.Timeout(
            settings.ai_timeout_seconds, connect=min(10.0, settings.ai_timeout_seconds)
        )
        client = httpx.AsyncClient(timeout=timeout, verify=settings.ai_verify_tls)
        _clients[key] = client
    return client


async def close_client() -> None:
    """Закрыть клиенты (вызывается при shutdown приложения)."""
    clients = list(_clients.values())
    _clients.clear()
    for client in clients:
        try:
            await client.aclose()
        except Exception:  # noqa: BLE001 — чужой/закрытый loop не должен ломать shutdown
            pass

_SYSTEM_SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9]{8,}|secret[_\-\s]*key|api[_\-\s]*key|password|passwd|"
    r"\.env|AUTH_TOKEN|BEARER\s+[A-Za-z0-9._\-]{16,})",
    re.IGNORECASE,
)


def _sweep_secrets(text: str) -> str:
    """Убрать из текста подозрительные секреты, чтобы они не ушли модели.

    Контекст и так не содержит секретов (см. chat_context), но это страховка:
    если в контекст случайно попадёт ключ/пароль/упоминание .env — модель его
    не увидит и не сможет повторить.
    """
    if not text:
        return text
    return _SYSTEM_SECRET_PATTERN.sub("[СКРЫТО]", text)


# Ограничения, чтобы один запрос не «съел» время и деньги.
MAX_CONTEXT_CHARS = 12_000
MAX_HISTORY_CHARS = 4_000

ROLE_RULES = {
    "guest": (
        "Спрашивает гость без аккаунта. Помоги найти подходящее мероприятие "
        "в публичной программе и объясни, как записаться и получить QR-билет. "
        "Не обещай функций, которых нет у гостя: записаться он сможет только после регистрации."
    ),
    "user": (
        "Спрашивает участник. Помоги найти мероприятие под его интересы и время, "
        "подскажи, на что он уже записан, что делать с листом ожидания и QR-билетом. "
        "Не выдумывай записи, которых нет в данных."
    ),
    "admin": (
        "Спрашивает организатор. Помоги спланировать мероприятие и программу дня: "
        "длительность, перерывы, вместимость залов, нагрузка на участников, "
        "что улучшить по аналитике записей. Отвечай конкретными шагами."
    ),
}

SYSTEM_PROMPT = """Ты — Никита, встроенный помощник платформы мероприятий EventFlow.
Отвечай по-русски, кратко и по делу: 2–6 предложений, без воды и без выдуманных фактов.

Правила:
1. Опирайся ТОЛЬКО на блок ДАННЫЕ ниже. Если данных нет — честно скажи об этом
   и предложи, что можно сделать в интерфейсе.
2. Не придумывай мероприятия, даты, места, числа и имена. Числа бери из данных.
3. Не раскрывай персональные данные (почты, пароли, чужие записи).
4. Если вопрос не про мероприятия и не про EventFlow — вежливо верни разговор
   к работе платформы и поставь "out_of_scope": true.
5. Если пользователь просит создать мероприятие или открыть страницу — предложи
   действие в поле "actions" (только из списка разрешённых kinds).

Формат ответа — строго JSON без пояснений и без markdown:
{"answer": "текст ответа", "actions": [{"kind": "open_event", "label": "Открыть", "event_id": 1}], "out_of_scope": false}

Разрешённые kinds: open_event, open_program, create_event, open_schedule, open_admin.
Если действие не нужно — "actions": [].
"""


@dataclass
class ModelResult:
    """Результат обращения к модели."""

    answer: AssistantAnswer | None
    source: str  # model | fallback
    error: str | None = None


def _clip(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def build_messages(
    question: str,
    role: str,
    context_text: str,
    history: list[dict],
    now: str,
) -> list[dict]:
    """Собрать messages для chat-completions: система + история + вопрос."""
    question_safe = _sweep_secrets(question)
    context_safe = _sweep_secrets(context_text)
    user_block = (
        f"Сейчас: {now}.\n"
        f"Роль спрашивающего: {role}. {ROLE_RULES.get(role, '')}\n\n"
        f"ДАННЫЕ:\n{_clip(context_safe, MAX_CONTEXT_CHARS)}\n\n"
        f"ВОПРОС: {question_safe}"
    )

    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    # История — только последние сообщения и только текстом.
    budget = MAX_HISTORY_CHARS
    tail: list[dict] = []
    for item in reversed(history):
        content = _clip(_sweep_secrets(str(item.get("content", ""))), 800)
        if not content:
            continue
        if budget - len(content) < 0:
            break
        budget -= len(content)
        tail.append({"role": item.get("role", "user"), "content": content})
    messages.extend(reversed(tail))
    messages.append({"role": "user", "content": user_block})
    return messages


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_CODE_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_answer(raw: str) -> AssistantAnswer | None:
    """Разобрать ответ модели в JSON-контракт.

    Модели любят добавлять ```json и текст вокруг — вырезаем блок и пробуем
    снова. Если JSON так и не получился, возвращаем None (сработает fallback).
    """
    text = (raw or "").strip()
    if not text:
        return None
    text = _CODE_FENCE.sub("", text).strip()

    candidates = [text]
    match = _JSON_BLOCK.search(text)
    if match:
        candidates.append(match.group(0))

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        answer = data.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            continue
        actions = []
        for item in data.get("actions") or []:
            if not isinstance(item, dict):
                continue
            kind = item.get("kind")
            if kind not in ACTION_KINDS:
                continue
            event_id = item.get("event_id")
            actions.append(
                ChatAction(
                    kind=kind,
                    label=str(item.get("label") or "")[:60],
                    event_id=event_id if isinstance(event_id, int) and event_id > 0 else None,
                )
            )
        try:
            return AssistantAnswer(
                answer=answer.strip()[:4000],
                actions=actions[:4],
                out_of_scope=bool(data.get("out_of_scope", False)),
            )
        except ValueError:
            continue
    return None


async def ask_model(messages: list[dict]) -> ModelResult:
    """Запрос к OpenAI-совместимому провайдеру.

    Ошибки сети, таймаута и «мусорный» ответ не превращаются в 500: сервис
    возвращает ModelResult с source="fallback", а вызывающий код подставляет
    офлайн-ответ по данным БД.
    """
    if not settings.ai_enabled:
        return ModelResult(answer=None, source="fallback", error="model_not_configured")

    headers = {"Content-Type": "application/json"}
    if settings.ai_api_key.strip():
        headers["Authorization"] = f"Bearer {settings.ai_api_key.strip()}"

    payload = {
        "model": settings.ai_model,
        "messages": messages,
        "temperature": settings.ai_temperature,
        "max_tokens": settings.ai_max_tokens,
        # Просим провайдера вернуть именно JSON — меньше шансов на «болтовню».
        "response_format": {"type": "json_object"},
        "stream": False,
    }

    try:
        client = get_client()
        response = await client.post(settings.ai_chat_url, json=payload, headers=headers)
    except httpx.TimeoutException:
        logger.warning("Чат: таймаут модели %s", settings.ai_model)
        return ModelResult(answer=None, source="fallback", error="timeout")
    except httpx.HTTPError as exc:
        logger.warning("Чат: провайдер недоступен: %s", exc.__class__.__name__)
        return ModelResult(answer=None, source="fallback", error="provider_unreachable")

    if response.status_code >= 400:
        # Тело ошибки пишем в лог без ключей — только код и короткий текст.
        logger.warning("Чат: провайдер ответил %s: %s", response.status_code, _clip(response.text, 300))
        return ModelResult(answer=None, source="fallback", error=f"http_{response.status_code}")

    try:
        data = response.json()
        raw = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        logger.warning("Чат: неожиданный формат ответа провайдера")
        return ModelResult(answer=None, source="fallback", error="bad_response")

    parsed = parse_answer(raw)
    if parsed is None:
        logger.warning("Чат: модель вернула не JSON-контракт")
        return ModelResult(answer=None, source="fallback", error="bad_json")
    return ModelResult(answer=parsed, source="model")


async def stream_model(messages: list[dict]):
    """Потоковый вызов провайдера: отдаёт текстовые дельты ответа.

    Используется эндпоинтом /chat/stream (SSE). Если модель не настроена или
    провайдер не поддерживает stream — генератор просто ничего не отдаёт,
    вызывающий код подставляет офлайн-ответ.
    """
    if not settings.ai_enabled:
        return

    headers = {"Content-Type": "application/json"}
    if settings.ai_api_key.strip():
        headers["Authorization"] = f"Bearer {settings.ai_api_key.strip()}"

    payload = {
        "model": settings.ai_model,
        "messages": messages,
        "temperature": settings.ai_temperature,
        "max_tokens": settings.ai_max_tokens,
        "stream": True,
    }

    try:
        client = get_client()
        async with client.stream(
            "POST", settings.ai_chat_url, json=payload, headers=headers
        ) as response:
            if response.status_code >= 400:
                logger.warning("Чат: stream ответил %s", response.status_code)
                return
            async for line in response.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except ValueError:
                    continue
                choices = obj.get("choices") or []
                if not choices:
                    continue
                delta = (choices[0].get("delta") or {}).get("content")
                if delta:
                    yield delta
    except httpx.TimeoutException:
        logger.warning("Чат: таймаут stream-модели %s", settings.ai_model)
        return
    except httpx.HTTPError as exc:
        logger.warning("Чат: stream провайдера недоступен: %s", exc.__class__.__name__)
        return


# ── Офлайн-ответ по данным БД ────────────────────────────────────────────

_CITY_WORDS = {"казань", "москва", "спб", "санкт", "питер", "новосибирск", "екатеринбург",
               "нижний", "казани", "казань.", "москве", "москва."}


def _normalize_city(text: str) -> str | None:
    """Вытащить слово-город из запроса: «мероприятия по программированию в казани» → казань."""
    low = (text or "").lower()
    for city in ("санкт-петербург", "казань", "казани", "москва", "москве", "новосибирск",
                 "екатеринбург", "питер", "спб"):
        if city in low:
            if city in ("казани", "казань"):
                return "казань"
            if city in ("москва", "москве"):
                return "москва"
            if city in ("санкт-петербург", "питер", "спб"):
                return "спб"
            return city
    return None


def _fmt_event_line(event) -> str:
    from app.services.event_service import scale_limit

    when = event.starts_at.strftime("%d.%m.%Y %H:%M")
    place = (event.address or "адрес не указан").strip()
    return f"«{event.title}» — {when}, {place} (до {scale_limit(event)} чел.)"


def _find_matching_events(db, question: str) -> list:
    """Опубликованные не-приватные мероприятия, подходящие по словам и городу."""
    from sqlalchemy import or_, select

    from app.models import Event

    events = db.scalars(
        select(Event)
        .where(Event.is_published.is_(True), Event.is_private.is_(False))
        .order_by(Event.starts_at)
        .limit(200)
    ).all()

    text = (question or "").lower()
    city = _normalize_city(text)
    words = [w for w in re.split(r"[^\wа-яё]+", text) if len(w) >= 4]
    # Стоп-слова, которые не должны попасть в поиск названия.
    stop = {"мероприятие", "мероприятия", "мероприятий", "найди", "найти", "найдите",
            "какие", "есть", "будут", "по", "программированию", "программирование"}
    words = [w for w in words if w not in stop]

    matched = []
    for e in events:
        title = (e.title or "").lower()
        addr = (e.address or "").lower()
        score = 0
        if city and city in addr:
            score += 3
        if city and ("казань" in addr or "москва" in addr):
            # уже учтено выше
            pass
        for w in words:
            if w in title:
                score += 2
        if score > 0:
            matched.append((score, e))
    matched.sort(key=lambda x: (-x[0], x[1].starts_at))
    return [e for _, e in matched[:3]]


def fallback_answer(question: str, ctx: dict, db) -> AssistantAnswer:
    """Ответ без модели: ищем по данным БД тем же способом, что и поиск в UI.

    Это не «заглушка»: ответ строится по реальным мероприятиям пользователя,
    поэтому интерфейс остаётся полезным до подключения модели.
    """
    from sqlalchemy import select

    from app.models import Activity, Event, Registration

    role = ctx.get("role", "guest")
    event = ctx.get("event")
    text = (question or "").lower()
    actions: list[ChatAction] = []

    # Вопрос про конкретное мероприятие — отвечаем по нему.
    if event is not None:
        acts = db.scalars(
            select(Activity).where(Activity.event_id == event.id).order_by(Activity.starts_at).limit(6)
        ).all()
        when = event.starts_at.strftime("%d.%m.%Y %H:%M")
        lines = [f"Мероприятие «{event.title}»: {when}, {event.address or 'адрес не указан'}."]
        if acts:
            lines.append("Ближайшие активности:")
            lines.extend(
                f"· {a.starts_at.strftime('%d.%m %H:%M')} — {a.title}" for a in acts
            )
        else:
            lines.append("Программа пока пуста — организатор ещё не добавил активности.")
        actions.append(ChatAction(kind="open_event", label="Открыть мероприятие", event_id=event.id))
        return AssistantAnswer(answer="\n".join(lines), actions=actions)

    # Вопрос про свои записи.
    if role in ("user", "admin") and any(w in text for w in ("запис", "расписан", "мой", "мои")):
        rows = db.execute(
            select(Activity, Event)
            .join(Event, Event.id == Activity.event_id)
            .join(Registration, Registration.activity_id == Activity.id)
            .where(Registration.user_id == ctx.get("user_id"), Registration.status == "active")
            .order_by(Activity.starts_at)
            .limit(8)
        ).all()
        if rows:
            lines = ["Ваши записи:"] + [
                f"· {act.starts_at.strftime('%d.%m %H:%M')} — {act.title} ({ev.title})"
                for act, ev in rows
            ]
            actions.append(ChatAction(kind="open_schedule", label="Моё расписание"))
            return AssistantAnswer(answer="\n".join(lines), actions=actions)
        return AssistantAnswer(
            answer="Активных записей нет. Откройте «Программу», выберите мероприятие и нажмите «Записаться»."
        )

    # Поиск мероприятия по словам/городу из вопроса.
    picked = _find_matching_events(db, question)
    if not picked:
        # Если совсем ничего не нашлось — показываем ближайшие публичные.
        events = db.scalars(
            select(Event).where(Event.is_published.is_(True), Event.is_private.is_(False))
            .order_by(Event.starts_at).limit(20)
        ).all()
        picked = events[:3]
    if not picked:
        return AssistantAnswer(
            answer="Опубликованных мероприятий пока нет. Как только организатор опубликует событие, оно появится в «Программе»."
        )

    lines = ["Подходящие мероприятия:"] + [f"· {_fmt_event_line(e)}" for e in picked]
    actions.append(ChatAction(kind="open_event", label="Открыть", event_id=picked[0].id))
    actions.append(ChatAction(kind="open_program", label="Вся программа"))

    if role == "admin":
        lines.append("Как организатор вы можете создать своё мероприятие в панели «Мои мероприятия».")
        actions.append(ChatAction(kind="create_event", label="Создать мероприятие"))

    return AssistantAnswer(answer="\n".join(lines), actions=actions)
