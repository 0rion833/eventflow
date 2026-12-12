"""ИИ-помощник: чат с моделью, история диалога, состояние.

Правила:
- писать может любой авторизованный пользователь (гость без токена — 401);
- роль и данные определяет сервер: клиент присылает только текст и `event_id`;
- лимиты: N сообщений в минуту на пользователя и суточный потолок;
- если модель не настроена/не ответила — офлайн-ответ по данным БД,
  клиент видит честный `source: fallback`;
- история хранится по пользователю и мероприятию, чужие диалоги не видны.
"""

import json
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.async_utils import in_thread
from app.core.config import settings
from app.core.ratelimit import client_ip, hit
from app.models import ChatMessage, ChatThread, Event, User
from app.schemas.chat import (
    ChatAsk,
    ChatHistory,
    ChatMessageRead,
    ChatReply,
    ChatStatus,
    ChatThreadRead,
)
from app.services.chat_context import build_context, role_of, suggestions_for
from app.services import chat_service
from app.services.event_service import event_role

logger = logging.getLogger("eventflow.chat")

router = APIRouter(prefix="/chat", tags=["chat"])

# Сколько сообщений отдавать в истории за один запрос.
HISTORY_LIMIT = 100


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _sse(event: str, data: dict) -> str:
    """Один SSE-кадр: event + JSON-данные."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _enforce_limits(user: User, db: Session) -> None:
    """Поминутный и суточный лимиты чата (общие для /ask и /stream)."""
    minute_limit = settings.rate_limit_chat_per_minute
    if minute_limit > 0 and not hit(f"chat:{user.id}", minute_limit, 60.0):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком часто. Подождите минуту (лимит {minute_limit} сообщений).",
            headers={"Retry-After": "60"},
        )
    daily_limit = settings.ai_daily_requests_per_user
    if daily_limit > 0 and await in_thread(_daily_used, db, user) >= daily_limit:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Дневной лимит обращений к помощнику исчерпан ({daily_limit}).",
            headers={"Retry-After": "3600"},
        )


def _fallback_stream(question: str, ctx: dict):
    """Офлайн-ответ в отдельной сессии (стрим живёт дольше зависимости)."""
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        return chat_service.fallback_answer(question, ctx, session)
    finally:
        session.close()


def _store_stream(thread_id: int, question: str, answer: str, source: str) -> None:
    """Сохранить пару сообщений после завершения стрима."""
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        session.add(ChatMessage(thread_id=thread_id, role="user", content=question, source="user"))
        session.add(
            ChatMessage(thread_id=thread_id, role="assistant", content=answer, source=source)
        )
        thread = session.get(ChatThread, thread_id)
        if thread is not None:
            thread.updated_at = _utcnow()
        session.commit()
    finally:
        session.close()


def _daily_used(db: Session, user: User) -> int:
    """Сколько сообщений пользователь отправил за сегодня (UTC)."""
    since = _utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.scalar(
            select(func.count(ChatMessage.id))
            .select_from(ChatMessage)
            .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
            .where(
                ChatThread.user_id == user.id,
                ChatMessage.role == "user",
                ChatMessage.created_at >= since,
            )
        )
        or 0
    )


def _get_or_create_thread(db: Session, user: User, event_id: int | None) -> ChatThread:
    """Диалог пользователя по контексту: общий (event_id=None) или по событию."""
    thread = db.scalar(
        select(ChatThread).where(
            ChatThread.user_id == user.id,
            ChatThread.event_id.is_(None) if event_id is None else ChatThread.event_id == event_id,
        )
    )
    if thread is not None:
        return thread
    thread = ChatThread(user_id=user.id, event_id=event_id, title="Диалог с Никитой")
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread


def _history(db: Session, thread_id: int, limit: int) -> list[ChatMessage]:
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def _visible_event(db: Session, user: User, event_id: int) -> Event:
    """Мероприятие для контекста: чужое закрытое — 404, без раскрытия названия."""
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    if event.is_private and event.organizer_id != user.id and event_role(db, event, user) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    return event


def _prepare(question: str, user: User, event_id: int | None, db: Session) -> dict:
    """Синхронная часть (БД): доступ к событию, контекст, история."""
    if event_id is not None:
        _visible_event(db, user, event_id)
    ctx = build_context(db, user, event_id)
    ctx["user_id"] = user.id
    thread = _get_or_create_thread(db, user, event_id)
    history = _history(db, thread.id, max(2, settings.ai_history_messages))
    return {"thread": thread, "ctx": ctx, "history": history}


@router.get("/status", response_model=ChatStatus)
def chat_status(user: User = Depends(get_current_user)):
    """Состояние помощника: работает модель или офлайн-режим, лимиты, подсказки."""
    role = role_of(user)
    return ChatStatus(
        enabled=settings.ai_enabled,
        model=settings.ai_model or None,
        mode="model" if settings.ai_enabled else "fallback",
        rate_limit_per_minute=settings.rate_limit_chat_per_minute,
        daily_limit=settings.ai_daily_requests_per_user,
        role=role,
        suggestions=suggestions_for(role),
    )


@router.get("/history", response_model=ChatHistory)
def chat_history(
    event_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """История диалога (старые сверху). Если диалога ещё нет — пустой список."""
    if event_id is not None:
        _visible_event(db, user, event_id)
    thread = db.scalar(
        select(ChatThread).where(
            ChatThread.user_id == user.id,
            ChatThread.event_id.is_(None) if event_id is None else ChatThread.event_id == event_id,
        )
    )
    if thread is None:
        return ChatHistory(thread_id=None, event_id=event_id, messages=[], total=0)

    total = int(
        db.scalar(select(func.count(ChatMessage.id)).where(ChatMessage.thread_id == thread.id)) or 0
    )
    rows = _history(db, thread.id, HISTORY_LIMIT)
    return ChatHistory(
        thread_id=thread.id,
        event_id=thread.event_id,
        messages=[ChatMessageRead.model_validate(m) for m in rows],
        total=total,
    )


@router.get("/threads", response_model=list[ChatThreadRead])
def chat_threads(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Список диалогов пользователя (общий и по мероприятиям)."""
    rows = db.scalars(
        select(ChatThread)
        .where(ChatThread.user_id == user.id)
        .order_by(ChatThread.updated_at.desc())
        .limit(50)
    ).all()
    return [ChatThreadRead.model_validate(t) for t in rows]


@router.post("/ask", response_model=ChatReply)
async def chat_ask(
    body: ChatAsk,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Задать вопрос помощнику.

    Порядок: лимиты → доступ к мероприятию → контекст из БД (в потоке) →
    запрос к модели (async, не блокирует event loop) → сохранение пары
    сообщений. Любая проблема модели превращается в офлайн-ответ, а не в 500.
    """
    started = time.monotonic()

    # Поминутный и суточный лимиты — дешёвая проверка до любых запросов в БД.
    await _enforce_limits(user, db)

    prepared = await in_thread(_prepare, body.message, user, body.event_id, db)
    thread: ChatThread = prepared["thread"]
    ctx: dict = prepared["ctx"]
    history: list[ChatMessage] = prepared["history"]

    messages = chat_service.build_messages(
        question=body.message,
        role=ctx["role"],
        context_text=ctx["text"],
        history=[{"role": m.role, "content": m.content} for m in history],
        now=ctx["now"],
    )

    result = await chat_service.ask_model(messages)

    if result.answer is not None:
        answer = result.answer
        source = "model"
    else:
        # Модель не настроена или не ответила — отвечаем по данным БД.
        answer = await in_thread(chat_service.fallback_answer, body.message, ctx, db)
        source = "fallback"
        if result.error:
            logger.info("Чат: офлайн-ответ (причина: %s)", result.error)

    def _store() -> ChatMessage | None:
        """Сохранить пару «вопрос-ответ» и вернуть хранимый ответ (или None)."""
        if body.save:
            db.add(ChatMessage(thread_id=thread.id, role="user", content=body.message, source="user"))
        reply = ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content=answer.answer,
            source=source,
        )
        if not body.save:
            return None
        db.add(reply)
        thread.updated_at = _utcnow()
        db.commit()
        db.refresh(reply)
        return reply

    saved = await in_thread(_store)

    elapsed_ms = int((time.monotonic() - started) * 1000)
    logger.info(
        "Чат: user=%s role=%s event=%s source=%s %d мс",
        user.id, ctx["role"], body.event_id, source, elapsed_ms,
    )

    return ChatReply(
        thread_id=thread.id,
        message=ChatMessageRead.model_validate(saved) if saved is not None else None,
        answer=answer.answer,
        source=source,
        actions=answer.actions,
        role=ctx["role"],
        model=(settings.ai_model or None) if source == "model" else None,
        elapsed_ms=elapsed_ms,
    )


@router.post("/stream")
async def chat_ask_stream(
    body: ChatAsk,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Потоковый ответ (SSE): meta → delta* → done.

    Тот же контекст и лимиты, что у /ask. Если модель не настроена или
    провайдер не умеет stream — придёт один офлайн-ответ в событии done.
    """
    started = time.monotonic()
    await _enforce_limits(user, db)

    prepared = await in_thread(_prepare, body.message, user, body.event_id, db)
    thread: ChatThread = prepared["thread"]
    ctx: dict = prepared["ctx"]
    history: list[ChatMessage] = prepared["history"]

    messages = chat_service.build_messages(
        question=body.message,
        role=ctx["role"],
        context_text=ctx["text"],
        history=[{"role": m.role, "content": m.content} for m in history],
        now=ctx["now"],
    )

    async def event_stream():
        yield _sse("meta", {"role": ctx["role"], "model": settings.ai_model or None})
        parts: list[str] = []
        async for delta in chat_service.stream_model(messages):
            parts.append(delta)
            yield _sse("delta", {"text": delta})

        full = "".join(parts).strip()
        answer = chat_service.parse_answer(full) if full else None
        source = "model" if answer is not None else "fallback"
        if answer is None:
            answer = await in_thread(_fallback_stream, body.message, ctx)

        yield _sse(
            "done",
            {
                "thread_id": thread.id,
                "answer": answer.answer,
                "actions": [action.model_dump() for action in answer.actions],
                "source": source,
                "role": ctx["role"],
                "model": (settings.ai_model or None) if source == "model" else None,
                "elapsed_ms": int((time.monotonic() - started) * 1000),
            },
        )
        if body.save:
            await in_thread(_store_stream, thread.id, body.message, answer.answer, source)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT)
def clear_history(
    event_id: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Очистить историю диалога (свой диалог, чужой удалить нельзя)."""
    thread = db.scalar(
        select(ChatThread).where(
            ChatThread.user_id == user.id,
            ChatThread.event_id.is_(None) if event_id is None else ChatThread.event_id == event_id,
        )
    )
    if thread is None:
        return
    db.execute(delete(ChatMessage).where(ChatMessage.thread_id == thread.id))
    db.commit()


# ── Служебное ────────────────────────────────────────────────────────────

@router.get("/limits")
def chat_limits(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Сколько осталось: суточный лимит и IP клиента (для диагностики лимитов)."""
    used = _daily_used(db, user)
    limit = settings.ai_daily_requests_per_user
    return {
        "daily_limit": limit,
        "used_today": used,
        "left_today": max(0, limit - used) if limit > 0 else None,
        "per_minute": settings.rate_limit_chat_per_minute,
        "ip": client_ip(request),
    }
