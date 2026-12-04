# EventFlow

Платформа мероприятий: FastAPI + React (Vite) + SQLite/PostgreSQL.

## Структура репозитория

| Папка | Что внутри | Деплой |
| --- | --- | --- |
| `eventflow_b/` | Бэкенд FastAPI (`app/`), миграции Alembic, тесты, Dockerfile | Vercel (Python serverless) → API |
| `eventflow_b/front/` | React SPA (Vite + Tailwind v4), сборка в `dist/` | Vercel (static/vite) → сайт |
| `front/` | HTML-макеты страниц (референс дизайна), не участвуют в сборке | не деплоится |

## Локальный запуск

```powershell
cd eventflow_b
Copy-Item .env.example .env      # и замените SECRET_KEY
py -m venv .venv313
.\.venv313\Scripts\Activate.ps1
pip install -r requirements.txt
cd front; npm install; cd ..
python run.py                    # бэкенд :8000, фронт :8080
```

Тесты: `python -m pytest tests -q` (бэкенд), `npm test` + `npm run build` (фронт).

## Деплой на Vercel

Создаются **два** проекта Vercel в одной команде (org `0rion833`):

1. **eventflow-api** — Root Directory `eventflow_b`, Framework Preset *Other*.
   Точка входа `eventflow_b/api/index.py`, маршрутизация — `eventflow_b/vercel.json`.
2. **eventflow-web** — Root Directory `eventflow_b/front`, Framework Preset *Vite*.
   Сборка `npm run build`, каталог `dist`, маршрутизация — `eventflow_b/front/vercel.json`.

### Переменные окружения проекта eventflow-api

| Переменная | Значение |
| --- | --- |
| `SECRET_KEY` | 48+ случайных символов (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `DATABASE_URL` | `postgresql+pg8000://user:pass@host/db?sslmode=require` (Neon/Supabase) |
| `PG_SCHEMA` | необязательно, если база общая |
| `CORS_ORIGINS` | `https://<домен-сайта>` |
| `PUBLIC_BASE_URL` | `https://<домен-сайта>` |
| `ORGANIZER_INVITE_CODE` | секретный код организатора |
| `TRUST_PROXY_HEADERS` | `true` (Vercel стоит за прокси) |

> **Важно:** serverless-функции Vercel не имеют постоянного диска.
> SQLite там не работает — нужен внешний PostgreSQL. Файлы из `static/uploads/`
> в проде тоже не сохраняются: нужен S3/R2 или отказ от загрузок.

### Один домен вместо двух (без CORS)

В `eventflow_b/front/vercel.json` замените `https://eventflow-api.vercel.app`
на реальный домен API-проекта. Тогда фронт ходит на `/api/...` своего же домена,
а Vercel проксирует запросы в API — CORS не нужен.

### Секреты GitHub Actions

`Settings → Secrets and variables → Actions`:

- `VERCEL_TOKEN` — токен из Vercel → Account Settings → Tokens
- `VERCEL_ORG_ID` — Vercel → Team Settings → General → Team ID
- `VERCEL_PROJECT_ID_API`, `VERCEL_PROJECT_ID_WEB` — Project Settings → General → Project ID
- `PROD_DATABASE_URL` — строка подключения к Postgres
- `SECRET_KEY`, `PG_SCHEMA` — те же, что в Vercel

### Workflow

- `.github/workflows/ci.yml` — на push/PR: `pytest` + `npm run build` + `vitest`.
- `.github/workflows/deploy-vercel.yml` — после успешного CI на `main`:
  `alembic upgrade head` → `app.seed` → deploy API → deploy SPA.
