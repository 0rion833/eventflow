"""Ограничение частоты запросов (in-memory, на процесс).

Зачем: перебор паролей и массовая регистрация — самые дешёвые атаки на такой
сервис. Полноценный Redis здесь избыточен, а простой счётчик по IP закрывает
основной сценарий и не даёт серверу «лечь» от потока запросов.

Ограничения:
- счётчики живут в памяти процесса (несколько воркеров считают отдельно);
- при перезапуске счётчики сбрасываются — это осознанный компромисс.
"""

import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import settings

# Ключ → отметки времени запросов (монотонные секунды).
_hits: dict[str, deque[float]] = {}
_lock = Lock()

# Защита от роста памяти: когда ключей слишком много, выметаем устаревшие.
_MAX_KEYS = 5_000
_PRUNE_EVERY = 1_000


def client_ip(request: Request) -> str:
    """IP клиента для rate-limit.

    По умолчанию — реальный адрес соединения (`request.client.host`): он не
    подделывается клиентом. Заголовок X-Forwarded-For учитываем только при
    TRUST_PROXY_HEADERS=True (за приложением стоит настроенный прокси, который
    перезаписывает этот заголовок). Иначе любой может послать
    `X-Forwarded-For: 8.8.8.8` и обойти лимиты.
    """
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # Первый адрес в цепочке — клиент; остальные добавлены прокси.
            return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _prune(now: float, window: float) -> None:
    """Удалить ключи, у которых не осталось свежих отметок."""
    stale = [key for key, marks in _hits.items() if not marks or marks[-1] <= now - window]
    for key in stale:
        _hits.pop(key, None)


def hit(key: str, limit: int, window: float) -> bool:
    """Засчитать запрос. True — можно, False — лимит исчерпан."""
    if limit <= 0:
        return True

    now = time.monotonic()
    with _lock:
        marks = _hits.setdefault(key, deque())
        while marks and marks[0] <= now - window:
            marks.popleft()
        if len(marks) >= limit:
            return False
        marks.append(now)
        if len(_hits) > _MAX_KEYS or len(_hits) % _PRUNE_EVERY == 0:
            _prune(now, window)
        return True


def reset() -> None:
    """Сбросить все счётчики (используется в тестах)."""
    with _lock:
        _hits.clear()


def rate_limit(scope: str, limit: int, window_seconds: float = 60.0):
    """FastAPI-зависимость: не больше `limit` запросов за `window_seconds` с одного IP."""

    def dependency(request: Request) -> None:
        if limit <= 0:
            return
        if not hit(f"{scope}:{client_ip(request)}", limit, window_seconds):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Слишком много запросов. Повторите через {int(window_seconds)} с.",
                headers={"Retry-After": str(int(window_seconds))},
            )

    return dependency
