"""Асинхронные помощники.

SQLAlchemy-сессия синхронная (SQLite), поэтому тяжёлые чтения нельзя выполнять
прямо в event loop — они блокируют обработку других запросов. `in_thread`
уводит такую работу в пул потоков: сервер продолжает принимать запросы
(важно, когда сотни участников одновременно жмут «Записаться»).
"""

from collections.abc import Callable
from typing import Any, TypeVar

from starlette.concurrency import run_in_threadpool

T = TypeVar("T")


async def in_thread(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Выполнить синхронную функцию в пуле потоков, не блокируя event loop."""
    return await run_in_threadpool(fn, *args, **kwargs)