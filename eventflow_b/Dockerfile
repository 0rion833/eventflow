# EventFlow — production-образ: собранный React SPA + FastAPI в одном контейнере.
#
# В отличие от dev-режима (vite на :8080 + uvicorn на :8000) в контейнере
# бекенд сам раздаёт front/dist и /static, поэтому наружу нужен один порт.
#
# Сборка:
#   docker build -t eventflow .
#
# Запуск (SECRET_KEY обязателен, иначе JWT можно подделать):
#   docker run -d --name eventflow -p 8000:8000 \
#     -e SECRET_KEY="<48+ случайных байт>" \
#     -e PUBLIC_BASE_URL="https://eventflow.example.com" \
#     -v eventflow-data:/app/data \
#     -v eventflow-uploads:/app/static/uploads \
#     eventflow
#
# Важно: один процесс uvicorn (без --workers): лимиты логина/регистрации
# считаются в памяти процесса (AGENTS.md §9).

# ---- 1. Сборка фронтенда ----------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /build/front

COPY front/package.json front/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY front/ ./
RUN npm run build

# ---- 2. Runtime --------------------------------------------------------
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Зависимости отдельным слоем: меняются реже кода.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Бекенд и миграции.
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
COPY static ./static

# Собранный SPA — main.py отдаёт его по /.
COPY --from=frontend /build/front/dist ./front/dist

# SQLite-база и загрузки живут в volumes; заранее создаём каталоги и
# непривилегированного пользователя.
RUN mkdir -p /app/data /app/static/uploads && \
    useradd --create-home --uid 1000 appuser && \
    chown -R appuser:appuser /app

USER appuser

VOLUME ["/app/data", "/app/static/uploads"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).status == 200 else 1)"

# Миграции → демо-данные (сид идемпотентный) → сервер.
# Переменные окружения передавайте через -e или --env-file (SECRET_KEY,
# DATABASE_URL, PUBLIC_BASE_URL, CORS_ORIGINS, ORGANIZER_INVITE_CODE).
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
