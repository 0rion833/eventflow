"""EventFlow — точка входа FastAPI.

Запуск (из корня проекта):
    .venv\\Scripts\\python.exe -m uvicorn app.main:app --reload

Возможности:
- /api/v1/*   — REST API (интерактивный Swagger в /docs)
- /openapi.js — JS-обёртка над спецификацией (для фронта): window.API_SPEC = {...}
- /openapi.json — сырая спецификация OpenAPI
- /           — собранный SPA из front/dist (после `npm run build`)
"""

import json
import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import cors_origin_list, settings
from app.services.links import origin

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LOG_DIR = _PROJECT_ROOT / "data"
_LOG_FILE = _LOG_DIR / "server.log"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("eventflow")

# Дублируем логи в файл: локальная админка на 127.0.0.1:12000 показывает их
# организатору (запросы, ошибки, предупреждения безопасности).
try:
    _LOG_DIR.mkdir(parents=True, exist_ok=True)
    _file_handler = RotatingFileHandler(
        _LOG_FILE, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    _file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(_file_handler)
except OSError:
    logger.warning("Не удалось открыть файл лога %s", _LOG_FILE)

# Максимальный размер тела запроса: описание мероприятия — текст, гигабайты
# JSON серверу не нужны, а разбор такого тела съел бы всю память.
MAX_BODY_BYTES = 1 * 1024 * 1024  # 1 МиБ


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """Закрыть переиспользуемый клиент ИИ (httpx) при остановке приложения."""
    try:
        yield
    finally:
        try:
            from app.services.chat_service import close_client

            await close_client()
        except Exception:  # noqa: BLE001 — при остановке не должны падать
            pass


app = FastAPI(
    title="EventFlow API",
    description=(
        "Платформа мероприятий: расписание, регистрации, лист ожидания, "
        "QR-вход, закрытые события по ссылке-приглашению."
    ),
    version="2.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Сжатие JSON/HTML/JS: 450 КБ бандл и списки мероприятий уходят в 3–5 раз меньше.
app.add_middleware(GZipMiddleware, minimum_size=700)

app.include_router(api_router)


@app.get("/s/{payload:path}", include_in_schema=False)
def short_check(request: Request, payload: str):
    """Короткая ссылка из QR: редирект на страницу проверки."""
    target = payload
    if request.url.query:
        target = f"{payload}?{request.url.query}"
    return RedirectResponse(f"{origin(request)}/#/c/{target}", status_code=307)


@app.get("/api/v1/site/link", include_in_schema=False)
def site_link(request: Request):
    """Публичный адрес сайта (тот же, что в QR-ссылках).

    Нужен кнопке «Поделиться»: фронт не может сам узнать внешний адрес машины,
    поэтому спрашивает у бэка, который строит его по Правила origin().
    """
    return {"url": origin(request)}

# Собранный фронт (vite → front/dist). Если сборки нет, по / отдаём подсказку.
# В разработке страницу раздаёт vite (run.py поднимает его на 8080), а здесь —
# прод-вариант: одна сборка, без node_modules на сервере.
_FRONT_DIST = _PROJECT_ROOT / "front" / "dist"
_DIST_INDEX = _FRONT_DIST / "index.html"

# Статика — ТОЛЬКО данные эмодзи (vendor/gemoji + emoji/inline), их читает бекенд.
# Именно поэтому mount оставлен: эмодзи-картинки отдаются по /static/emoji/…
_STATIC_DIR = _PROJECT_ROOT / "static"
if _STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

# Ассеты сборки vite лежат в front/dist/assets.
if (_FRONT_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(_FRONT_DIST / "assets")), name="assets")

# Публичные ассеты vite (front/public → front/dist): пиксельный енот Никита и
# другие картинки. Без монтирования /nikita картинки енота отдавали 404.
if (_FRONT_DIST / "nikita").is_dir():
    app.mount("/nikita", StaticFiles(directory=str(_FRONT_DIST / "nikita")), name="nikita")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = datetime.now(timezone.utc)
    response = await call_next(request)
    duration_ms = (datetime.now(timezone.utc) - start).total_seconds() * 1000
    logger.info("%s %s -> %s (%.1f ms)", request.method, request.url.path, response.status_code, duration_ms)
    return response


@app.middleware("http")
async def limit_request_body(request: Request, call_next):
    """Отсечь гигантские тела запросов до разбора JSON.

    Без этого достаточно прислать 100 МБ описания, чтобы съесть память процесса.
    """
    length = request.headers.get("content-length")
    if length is not None:
        try:
            too_big = int(length) > MAX_BODY_BYTES
        except ValueError:
            too_big = True  # мусорный Content-Length — тоже отказ
        if too_big:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Слишком большой запрос (максимум {MAX_BODY_BYTES // 1024} КБ)"},
            )
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Базовые защитные заголовки для API и SPA."""
    response = await call_next(request)
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    headers.setdefault("Referrer-Policy", "no-referrer")
    # Камера нужна странице QR-входа, остальное датчикам не нужно.
    headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=(self)")
    if request.url.path.startswith("/api/"):
        # Ответы API содержат персональные данные — кешировать их нельзя.
        headers.setdefault("Cache-Control", "no-store")
    return response


_HASHED_ASSET = re.compile(r"-[A-Za-z0-9_]{8,}\.(?:js|css)$")


@app.middleware("http")
async def cache_static(request: Request, call_next):
    """Кэширование статики SPA: хешированные файлы — на год, остальное — на сутки.

    Vite добавляет хеш в имя (`index-BDbXTX6Z.js`), поэтому такие файлы можно
    смело отдавать `immutable`: при новой сборке имя изменится, и браузер
    скачает свежий файл. Это убирает повторную загрузку 450 КБ при переходах.
    """
    response = await call_next(request)
    path = request.url.path
    if path.startswith(("/assets/", "/nikita/")):
        if _HASHED_ASSET.search(path):
            response.headers.setdefault(
                "Cache-Control", "public, max-age=31536000, immutable"
            )
        else:
            response.headers.setdefault("Cache-Control", "public, max-age=86400")
    elif path == "/" or path.endswith(".html"):
        # index.html должен перепроверяться, чтобы новые хеши ассетов подхватились.
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Любая необработанная ошибка — в лог, а клиенту только общий текст.

    Так наружу не утекают трассировки и внутренние детали, а сервер продолжает
    обслуживать остальные запросы.
    """
    logger.exception("Необработанная ошибка: %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка сервера"})


# Предупреждения о небезопасных настройках — видны в логе сразу при старте.
for _warning in settings.security_warnings():
    logger.warning("SECURITY: %s", _warning)


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "app": "eventflow", "version": app.version}


@app.get("/health", include_in_schema=False)
@app.get("/api/health", include_in_schema=False)
def health_alias():
    """Короткие алиасы для внешних healthcheck'ов (по /health ходят мониторинг/прокси)."""
    return {"status": "ok", "app": "eventflow", "version": app.version}


@app.post("/api/v1/bootstrap", include_in_schema=False)
def bootstrap_schema(x_bootstrap_token: str | None = Header(default=None)):
    """Одноразовое применение DDL в production (закрыто BOOTSTRAP_TOKEN)."""
    expected = os.getenv("BOOTSTRAP_TOKEN", "")
    if (
        not expected
        or x_bootstrap_token is None
        or not secrets.compare_digest(expected, x_bootstrap_token)
    ):
        raise HTTPException(status_code=404)

    from sqlalchemy import text

    from app.db.session import engine

    statements = (
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION",
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION",
        """
        CREATE TABLE IF NOT EXISTS location_pings (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            latitude DOUBLE PRECISION NOT NULL,
            longitude DOUBLE PRECISION NOT NULL,
            accuracy DOUBLE PRECISION,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_location_pings_user_id ON location_pings (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_location_pings_event_id ON location_pings (event_id)",
        "CREATE INDEX IF NOT EXISTS ix_location_pings_event_created ON location_pings (event_id, created_at)",
        "CREATE INDEX IF NOT EXISTS ix_location_pings_user_event ON location_pings (user_id, event_id)",
        """
        CREATE TABLE IF NOT EXISTS user_locations (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            latitude DOUBLE PRECISION NOT NULL,
            longitude DOUBLE PRECISION NOT NULL,
            accuracy DOUBLE PRECISION,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT uq_user_locations_user UNIQUE (user_id)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_user_locations_user_id ON user_locations (user_id)",
        """
        CREATE TABLE IF NOT EXISTS chat_threads (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            event_id INTEGER REFERENCES events(id) ON DELETE CASCADE,
            title VARCHAR(120) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
            CONSTRAINT uq_chat_threads_user_event UNIQUE (user_id, event_id)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_chat_threads_user_id ON chat_threads (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_chat_threads_event_id ON chat_threads (event_id)",
        "CREATE INDEX IF NOT EXISTS ix_chat_threads_user_updated ON chat_threads (user_id, updated_at)",
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id SERIAL PRIMARY KEY,
            thread_id INTEGER NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
            role VARCHAR(16) NOT NULL,
            content TEXT NOT NULL,
            source VARCHAR(16) NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL,
            CONSTRAINT ck_chat_messages_role CHECK (role IN ('user', 'assistant'))
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_chat_messages_thread_id ON chat_messages (thread_id)",
        "CREATE INDEX IF NOT EXISTS ix_chat_messages_thread_created ON chat_messages (thread_id, created_at)",
        "CREATE INDEX IF NOT EXISTS ix_events_published_start ON events (is_published, starts_at)",
        "CREATE INDEX IF NOT EXISTS ix_events_organizer_start ON events (organizer_id, starts_at)",
        "CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)",
        "DELETE FROM alembic_version",
        "INSERT INTO alembic_version (version_num) VALUES ('b2e4f6a8c0d1')",
    )
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
    return {"ok": True, "revision": "b2e4f6a8c0d1"}


@app.get("/openapi.js", include_in_schema=False)
def openapi_js() -> Response:
    """JS с описанием API для фронта: window.API_SPEC = {...};"""
    js = "window.API_SPEC = " + json.dumps(app.openapi(), ensure_ascii=False) + ";"
    return Response(js, media_type="application/javascript; charset=utf-8")


@app.get("/", include_in_schema=False)
def index():
    """Главная страница — собранный SPA из front/dist (vite build).

    SPA использует HashRouter, поэтому одной точки входа достаточно: все
    внутренние маршруты живут после # и на сервер не уходят.
    """
    if _DIST_INDEX.exists():
        return FileResponse(_DIST_INDEX)
    return {
        "app": "eventflow",
        "note": "Фронт не собран. Выполните: cd front && npm install && npm run build",
        "dev": "или запустите `python run.py` — он поднимет vite на 8080",
        "api": "/docs",
    }