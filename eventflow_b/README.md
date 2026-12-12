# EventFlow — платформа мероприятий без накладок

FastAPI + SQLite, без Docker и nginx: только `uvicorn`. Для колледжа/опдника.

## Быстрый старт

```powershell
# 1) Виртуальное окружение
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2) Зависимости бекенда
pip install -r requirements.txt

# 3) Зависимости фронта
cd front
npm install
cd ..

# 4) Конфиг
Copy-Item .env.example .env   # и поменяйте SECRET_KEY

# 5) Запуск всего (миграции + демо-данные + бекенд + фронт)
python run.py
```

- Сайт (vite dev): **http://127.0.0.1:8080**
- API: http://127.0.0.1:8000/api/v1/health
- Swagger: http://127.0.0.1:8000/docs
- `python run.py --no-front` — только бекенд
- `python run.py --postgres` — PostgreSQL вместо SQLite (берёт `DATABASE_URL` из `.env`)
- `python run.py --reload` — автоперезагрузка uvicorn при правках бекенда
- `python run.py --port 8100 --front-port 3000` — другие порты
- `python run.py --open` — сразу открыть сайт в браузере

`run.py` сам проверяет занятость портов, ждёт готовности API (`/api/v1/health`)
и только потом поднимает vite — поэтому первые запросы из браузера не попадают
в ещё не запущенный бекенд. Ctrl+C гасит оба процесса вместе с дочерним node.

### Запуск по отдельности

```powershell
# бекенд — порт 8000
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# фронт (второй терминал) — порт 8080, прокси на 8000
cd front
$env:VITE_API_PROXY="http://127.0.0.1:8000"
npm run dev -- --port 8080
```

## PostgreSQL

Проект работает и на PostgreSQL (драйвер `pg8000`, чистый Python).

```powershell
# 1) Строка подключения (пример — база на 45555)
$env:DATABASE_URL="postgresql+pg8000://postgres:postgres@127.0.0.1:45555/eventflow"

# 2) Миграции Alembic (три ревизии: схема, спец-ID/адрес/блоки/реакции, индексы)
python -m alembic upgrade head

# 3) Демо-данные
python -m app.seed
```

Если база общая и в `public` уже лежит другая схема (например, со старыми
`uuid`-таблицами), не смешивайте типы — создайте отдельную схему:

```powershell
python -c "import pg8000.native as pg; c=pg.Connection(user='postgres',password='postgres',host='127.0.0.1',port=45555,database='eventflow'); c.run('CREATE SCHEMA IF NOT EXISTS eventflow_v2'); c.close()"
$env:PG_SCHEMA="eventflow_v2"
python -m alembic upgrade head     # миграции и alembic_version лягут в eventflow_v2
```

`PG_SCHEMA` переключает `search_path` и для приложения, и для миграций, поэтому
`uvicorn` после этого тоже работает в указанной схеме.

Готовая DDL без Alembic — `sql/schema.sql` (генерируется из моделей):
`python scripts/gen_schema_pg.py`, применение — `psql ... -f sql/schema.sql`
или `python scripts/apply_schema_pg.py` (кладет схему в `eventflow_v2`).

## Эмодзи

Пикер и реакции используют **анимированные эмодзи Microsoft Fluent** из
открытого репозитория `Tarikul-Islam-Anik/Animated-Fluent-Emojis`:

- Библиотека лежит в `static/vendor/fluent/` — **1566 файлов WebP**, ~24 МБ.
  Исходники там весят ~2 ГБ, поэтому скрипт сборки уменьшает их до 48 px,
  прореживает кадры и пережимает в анимированный WebP (~20–30 КБ на файл).
- Пересобрать/докачать: `.venv\Scripts\python.exe scripts\build_fluent_emoji.py`
  (идемпотентно, есть `--limit` и `--workers`).
- Канон кодов и символов остаётся за **github/gemoji** —
  `static/vendor/gemoji/db/emoji.json` (`fire` ↔ 🔥), по нему эмодзи
  сопоставляются с файлами Fluent (совпало 1566 из 1870).
- `GET /api/v1/emoji` — каталог для пикера: `char` (🔥), `:fire:`, имя,
  категория, `animated_url` на WebP, а также прежние `svg_url`/`static_url`
  как запасные варианты. Избранные идут первыми.
- `GET /api/v1/emoji/{code}.svg` — сгенерированная SVG (SMIL, без CDN),
  кэшируется в `static/emoji/inline/`.
- `GET /api/v1/emoji/pack.zip` — набор SVG + `catalog.json`.
- Реакции на активностях: `POST/DELETE /activities/{id}/reactions?emoji=:fire:`
  (принимает и `fire`, и сам символ 🔥); ответ тоже содержит `animated_url`.
- Фронт берёт `animated_url`, а если картинка не загрузилась — откатывается на
  SVG и затем на системный символ, поэтому пустых клеток не бывает.

> Графика принадлежит Microsoft (Fluent Emoji), взята из названного
> репозитория для учебного проекта.

## Фронтенд

React 18 + TypeScript + Vite, без CSS-фреймворков — своя дизайн-система
«EventFlow Purple» (тёмная тема, фиолетово-фуксиевый акцент) в
`front/src/styles/global.css`.

| Маршрут | Страница | Что делает |
|---|---|---|
| `/` | Обзор | лендинг: возможности, ближайшие мероприятия |
| `/program` | Программа | поиск и фильтры по мероприятиям, группировка по месяцам |
| `/calendar` | Календарь | месяц мероприятий; многодневные отмечены в каждом дне |
| `/event/:id` | Мероприятие | расписание по дням, запись, лист ожидания, реакции, QR |
| `/schedule` | Моё расписание | записи участника, QR-билеты, спец-ID |
| `/admin` | Панель организатора | свои мероприятия, создание, публикация |
| `/check-in` | QR-вход | отметка присутствия по токену или камерой |
| `/login`, `/register/participant`, `/register/organizer` | Вход и регистрация | |

Вкладки панели организатора внутри мероприятия: **Программа · Аудитории ·
План дня · Аналитика · Участники · Настройки** (залы с лимитами, блоки-каркас
и пресет дня, выгрузки CSV, токен-приглашение для закрытых событий).

Полезно знать:

- API-клиент — `front/src/api/client.ts`, все типы — `front/src/api/types.ts`;
  покрыты все эндпоинты бекенда, включая CSV, аналитику и QR.
- Эмодзи-пикер берёт каталог с `GET /api/v1/emoji` (1870 символов) — отдельной
  копии данных на фронте нет.
- Загрузка файлов (CSV, QR-PNG) идёт с заголовком `Authorization`, поэтому
  `python run.py` поднимает vite с прокси на бекенд: `/api` и `/static`.
- Сборка: `cd front && npm run build` → `front/dist` (можно раздавать с любого
  статик-сервера; приложение использует `HashRouter`).
- Карта: создайте `front/.env` с `VITE_YANDEX_MAPS_API_KEY=...` (JavaScript API
  Яндекса; ключ ограничьте доменом в кабинете). Без ключа показываются координаты
  и подсказка, сайт работает. На телефоне карта стартует в 2D и грузится лениво,
  чтобы не тормозила; 3D (спутник) включается кнопкой.

## Безопасность и устойчивость

Что уже сделано на бекенде (без внешних сервисов):

| Механизм | Где | Зачем |
|---|---|---|
| PBKDF2-SHA256, 200k итераций, соль на пароль | `core/security.py` | пароли не хранятся в открытом виде; битый хэш не роняет вход |
| JWT: обязательные `exp` и `sub`, `iat`, leeway 10 c | `core/security.py` | токен без срока действия и без пользователя больше не принимается |
| Проверка `sub` без падений | `api/deps.py` | раньше токен с мусорным `sub` давал 500 вместо 401 |
| Ограничение частоты по IP (вход/регистрация) | `core/ratelimit.py` | защита от перебора паролей и массовой регистрации |
| Выдача токена ИИ только с localhost и/или по `X-Assistant-Admin-Key` | `routes/assistant_tools.py` | токен ИИ нельзя выпустить снаружи; выдача ограничена 5/мин |
| Отзыв токенов ИИ: точечно по `jti` и все — сменой `ASSISTANT_TOKEN_VERSION` | `services/assistant_service.py`, `core/security.py` | утёкший токен закрывается сразу, без ожидания `exp` |
| Скоупы ИИ `events:read/write`, фильтр секретов в промпте | `services/assistant_service.py`, `services/chat_service.py` | ИИ видит только мероприятия и не может выдать себе права |
| Одинаковое время ответа «нет пользователя» / «неверный пароль» | `services/auth_service.py` | нельзя перебрать, какие почты зарегистрированы |
| Гонки за места и повторная запись после отмены | `routes/registrations.py`, `services/reg_service.py` | не бывает переполнения зала и 500 на UNIQUE-ограничении |
| Лимит тела запроса 1 МиБ, лимиты длины текстов | `main.py`, `schemas/` | гигабайт JSON не съест память |
| Заголовки `nosniff`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` для API | `main.py` | базовая защита браузера и запрет кеширования персональных данных |
| Ошибки — в лог, клиенту общий текст | `main.py` | наружу не утекают трассировки |
| SQLite: WAL, `busy_timeout=30s`, `foreign_keys=ON`; PG: пул и `pool_recycle` | `db/session.py` | параллельные записи ждут, а не падают с «database is locked» |
| Геопозиция: только по кнопке, только записанные, TTL, удаление своих точек | `services/location_service.py`, `routes/locations.py` | нет скрытого сбора; организатор видит лишь согласившихся участников |
| «Моя геопозиция»: отдельно от событий, TTL 30 дней, не видна организаторам | `services/location_service.py` | рекомендации по расстоянию без раскрытия координат |
| Предупреждения при старте, если `SECRET_KEY`/invite-код дефолтные | `core/config.py`, `main.py` | небезопасные настройки видно сразу в логе |

Перед реальным запуском обязательно:

1. `SECRET_KEY` заменить на случайный (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
2. `ORGANIZER_INVITE_CODE` заменить на свой — иначе любой может стать организатором.
3. `CORS_ORIGINS` сузить до своего домена.
4. Не открывать наружу `/docs` и `/redoc`, если API не публичный.
5. Выдачу токена ИИ оставить только с localhost (`ASSISTANT_TOKEN_ISSUE_LOCAL_ONLY=true`)
   или задать `ASSISTANT_ADMIN_KEY`. При утечке токена — увеличить
   `ASSISTANT_TOKEN_VERSION` (отзовёт все) или `POST /assistant/revoke`.

Ограничение частоты считается в памяти процесса: при нескольких воркерах
счётчики у каждого свои. Для одного uvicorn (как в `run.py`) этого достаточно.

## Производительность

- **Список мероприятий без N+1**: агрегаты (дни, записи, комментарии) считаются
  пакетно — 5 запросов на страницу вместо 4 на каждое событие.
  Было **402** запроса на 100 событий, стало **6**.
- **Бенчмарк** (120 мероприятий, 100 в ответе): p50 **672 → 90 мс**,
  p95 **779 → 98 мс** — примерно в 7 раз быстрее.
- **GZip** для API/HTML/JS: бандл 450 КБ → 146 КБ, JSON — в 3–5 раз меньше.
- **Кэш статики**: хешированные ассеты (`index-*.js`) — `immutable` на год,
  картинки — на сутки, `index.html` — `no-cache` (чтобы подхватывать новые хеши).
- **SQLite**: WAL, `synchronous=NORMAL`, page cache 64 МБ, mmap 256 МБ,
  `temp_store=MEMORY`, `busy_timeout`.
- **Индексы**: `(is_published, starts_at)` и `(organizer_id, starts_at)` —
  миграция `f3c9a1d5e7b2`.
- **Фронтенд**: Google Fonts не блокируют первый рендер (`media="print"` →
  `all`), маскот первого экрана прелоадится (`fetchpriority="high"`).

## Тесты

```powershell
pip install -r requirements.txt
python -m pytest tests -q   # 144 теста
cd front; npm test          # 31 тест
```

- `tests/test_chat.py` — чат, лимиты, офлайн-ответ, потоковый SSE.
- `tests/test_assistant_tools.py` — токены ИИ, RBAC, поиск, отзыв (jti/версия).
- `tests/test_provider_contract.py` — реальный HTTP-провайдер: обычный и stream
  ответ (без моков, локальный сервер на 127.0.0.1).
- `tests/test_api.py`, `test_features.py`, `test_regressions.py` — API, залы,
  активности, очередь, QR, аналитика, регрессии.

Бенчмарк списка мероприятий (отдельная БД, рабочую не трогает):

```powershell
python tools/benchmark_events.py --events 200
```

## Роли

| Роль | Что может |
|---|---|
| guest | смотреть публичную программу (без токена) |
| user (участник) | записываться, лист ожидания, личное расписание, QR-вход |
| admin (организатор) | создавать мероприятия/залы/активности, список участников (ID+имя), аналитика |

Регистрация участника: логин, почта, имя, пароль.
Регистрация организатора: название организации, почта, пароль + пригласительный код (`ORGANIZER_INVITE_CODE`).

## Типы залов (жёсткие лимиты)

| Тип | Вместимость |
|---|---|
| auditorium (аудитория) | до 100 |
| conference (конференц-зал) | до 150 |
| assembly (актовый зал) | до 150 |
| city (городская площадка) | до 10 000 |

Лимит нельзя обойти: вместимость валидируется на сервере (нельзя поставить 999999999999).

## Идеи (бизнес-фишки)

- **Лист ожидания**: если мест нет — участник встаёт в очередь; при освобождении места первый из очереди автоматически попадает в мероприятие.
- **QR-вход**: участник получает QR **картинкой** (PNG/SVG) — кнопка «Показать QR»; организатор сканирует телефоном, присутствие отмечается.
- **Спец-ID профиля**: у каждого участника короткий код вида `EF-7K3M9Q` (без e-mail и внутреннего id) — для бейджа, списков и QR-визитки `/auth/me/qr.png`.
- **План дня организатора**: блоки-каркас — 09:00 регистрация, 13:00 обед, 17:00 закрытие. Есть пресет дня одним запросом; блок-сессию можно превратить в настоящую активность.
- **Расписание дня для участника**: `GET /events/{id}/schedule?date=…` — время, зал, описание и **кнопка «Показать на карте»** (ссылка на Яндекс.Карты по адресу мероприятия).
- **Эмодзи**: каталог в стиле GitHub (`:fire:`, `🔥`), анимированные SVG (анимация внутри файла, без CDN), скачивание пака `emoji/pack.zip` и реакции на активности.
- **ИИ-помощник «Никита»**: чат на всех страницах (кнопка с маскотом). Сервер сам определяет роль спрашивающего (гость/участник/организатор из JWT) и собирает контекст только из того, что пользователю разрешено видеть: публичная программа, свои записи, свои мероприятия. Ответ — строгий JSON-контракт (`answer` + кнопки-действия). Пока `AI_BASE_URL`/`AI_MODEL` не заданы, чат отвечает в офлайн-режиме по данным БД (`source: fallback`); при подключении любой OpenAI-совместимой модели (Ollama, LM Studio, облако) ответы идут через неё (`source: model`). Есть поминутный и суточный лимиты.
- **Assistant Tools API (ИИ-доступ к данным)**: отдельные эндпоинты `/api/v1/assistant/*` для ЛОКАЛЬНОЙ МОДЕЛИ (LoRA/QLoRA). ИИ работает по собственному JWT роли `assistant` со скоупами `events:read` / `events:write` — роль приходит в подписанном токене, а не в теле запроса, поэтому модель не может притвориться человеком или выдать себе права. ИИ видит ТОЛЬКО мероприятия (публичную программу и город), без пользователей/почт/паролей. Есть поиск по названию и городу («найди мероприятия по программированию в казани») с морфологией, создание мероприятий — только с scope `events:write`. Выдача токена скрыта из Swagger и в проде закрывается. Лимиты и асинхронность — как у остального API.
- **Геопозиция по согласию**: участник, записанный на мероприятие, по кнопке «Поделиться геопозицией» отправляет координаты; сервер считает расстояние до площадки (haversine) и возвращает его. Организатор видит последние точки **только записанных** людей — с расстоянием, точностью и временем; старые точки удаляются по `LOCATION_RETENTION_DAYS`. Участник может удалить свои координаты. Скрытого сбора нет.
- **«Рядом со мной»**: авторизованный пользователь по кнопке сохраняет свою геопозицию (отдельно от событийных точек). Сервер сортирует опубликованные мероприятия по расстоянию и отдаёт рекомендации `GET /events/nearby`; в ответе — только километры, без координат пользователя. Организаторам эта локация не видна; TTL `USER_LOCATION_RETENTION_DAYS` (30 дней), удаление кнопкой «Забыть».
- **Карта 2D/3D**: на странице мероприятия — Яндекс JavaScript API. На компьютере по умолчанию **3D (спутник)**, на телефоне — лёгкая **2D** (и при `navigator.connection.saveData`); карта грузится лениво при прокрутке, на телефоне ниже и с меньшим числом контролов. Кнопки **«Как добраться»** (пешком / транспорт / авто) открывают Яндекс.Карты с маршрутом от сохранённой геопозиции. Ключ — `VITE_YANDEX_MAPS_API_KEY` (без ключа показываются координаты и подсказка).
- **CSV для организатора**: участники (`participants.csv`) и расписание (`schedule.csv`) — с BOM, открываются в Excel с кириллицей.
- **Закрытые мероприятия**: организатор создаёт закрытое событие и получает ссылку-приглашение с hex-токеном. Токен **не хранится в БД** (вычисляется из SECRET_KEY через HMAC). Без токена — 404.
- **Расписание по дням**: у мероприятия есть `days_count` и список дней; активности привязаны к конкретному времени.
- **Пересечения**: нельзя записаться на две активности с пересечением; нельзя занять зал дважды в одно время.
- **Перенос** активности проверяет конфликты у всех записанных участников.
- **Производительность**: пакетные агрегаты вместо N+1, составные индексы в БД, тяжёлые чтения (аналитика, расписание, CSV) выполняются в пуле потоков — event loop не блокируется.

## Структура

```
app/
├─ main.py             # FastAPI + CORS + /openapi.js + SPA
├─ api/
│  ├─ deps.py          # текущий юзер, роли (guest/user/admin)
│  ├─ router.py        # сборка всех роутов
│  └─ routes/          # auth, events, rooms, activities, registrations, analytics, users, chat, assistant_tools
├─ core/
│  ├─ config.py        # настройки из .env
│  └─ security.py      # пароли, JWT, hex-токены (HMAC), QR, service-токены ИИ
├─ db/session.py       # SQLAlchemy engine + get_db
├─ models/entities.py  # ORM: users, events, rooms, activities, registrations, waitlist, chat_threads, chat_messages
├─ schemas/            # Pydantic-схемы (включая assistant.py — контракт ИИ)
└─ services/           # reg_service.py (бизнес-правила), chat_context.py + chat_service.py (ИИ-помощник),
                       # assistant_service.py (токены/поиск ИИ, RBAC)
alembic/               # миграции
data/                  # SQLite-БД (создаётся при миграции)
static/                # эмодзи (vendor/gemoji + emoji/inline)
front/dist/            # собранный SPA (npm run build) — его отдаёт FastAPI на /
```

## Главные эндпоинты

```
POST /api/v1/auth/register/participant   регистрация участника
POST /api/v1/auth/register/organizer     регистрация организатора (invite)
POST /api/v1/auth/login                  вход
GET  /api/v1/auth/me                     профиль (+ спец-ID public_code)
GET  /api/v1/auth/me/qr.png|svg          QR-визитка профиля (бейдж)

GET    /api/v1/events                    программа (?limit=50&offset=0)
POST   /api/v1/events                    создать мероприятие (admin, поле address — адрес)
GET    /api/v1/events/{id}               мероприятие (+ address, maps_url)
GET    /api/v1/events/{id}/invite        ссылка-приглашение (admin)
GET    /api/v1/events/{id}/schedule      расписание дня: блоки + активности, ?date=ГГГГ-ММ-ДД
POST   /api/v1/events/{id}/location      поделиться геопозицией (только записанные, с согласия)
DELETE /api/v1/events/{id}/location      удалить свои координаты
GET    /api/v1/events/{id}/locations     последние точки участников + расстояния (owner/manager)
GET    /api/v1/events/nearby            ближайшие мероприятия от «моей» геопозиции

PUT    /api/v1/users/me/location        сохранить свою геопозицию для рекомендаций
GET    /api/v1/users/me/location        своя геопозиция (другим недоступна)
DELETE /api/v1/users/me/location        забыть геопозицию
GET    /api/v1/events/{id}/blocks        план дня (блоки-каркас)
POST   /api/v1/events/{id}/blocks        добавить блок (admin)
POST   /api/v1/events/{id}/blocks/preset?date=…   готовый день 09:00–18:00 с обедом (admin)
POST   /api/v1/events/{id}/blocks/{bid}/activity  блок → активность с записью (admin)
POST   /api/v1/events/{id}/rooms         зал (тип + вместимость)
POST   /api/v1/events/{id}/activities    активность (зал, время, capacity)
POST   /api/v1/activities/{id}/registrations       записаться
POST   /api/v1/activities/{id}/waitlist           лист ожидания
DELETE /api/v1/activities/{id}/registrations/me   отмена (освобождает место → промоут)
GET    /api/v1/activities/{id}/registrations/me/qr        QR-токен + ссылки на картинку
GET    /api/v1/activities/{id}/registrations/me/qr.png    QR картинкой (кнопка «Показать QR»)
GET    /api/v1/activities/{id}/registrations/me/qr.svg    QR в SVG
POST   /api/v1/activities/{id}/check-in?token=…     QR-вход (admin)
GET    /api/v1/activities/{id}/reactions            реакции-эмодзи
POST   /api/v1/activities/{id}/reactions?emoji=:fire:   поставить реакцию
DELETE /api/v1/activities/{id}/reactions?emoji=fire     убрать реакцию

GET    /api/v1/chat/status      состояние помощника: модель или офлайн-режим, лимиты, подсказки
GET    /api/v1/chat/history     история диалога (?event_id=… для контекста мероприятия)
GET    /api/v1/chat/threads     список своих диалогов
POST   /api/v1/chat/ask         задать вопрос (role/контекст определяет сервер; ?save=false — не сохранять)
POST   /api/v1/chat/stream      потоковый ответ SSE: meta → delta* → done (fallback — в done)
DELETE /api/v1/chat/history     очистить свою историю
GET    /api/v1/chat/limits      остаток дневного лимита и IP клиента

# Assistant Tools (доступ ИИ; выдача токена — только localhost/по админ-ключу)
GET    /api/v1/assistant/token?role=organizer|participant|guest   выпустить JWT ИИ (скрыт из /docs)
POST   /api/v1/assistant/revoke  отозвать токен по jti или все (скрыт; localhost/админ-ключ)
POST   /api/v1/assistant/events/search   поиск публичных мероприятий (город+название, морфология)
POST   /api/v1/assistant/events          создать мероприятие (только scope events:write)
GET    /api/v1/assistant/me              роль и scope текущего токена ИИ

GET    /api/v1/emoji                     каталог эмодзи для пикера
GET    /api/v1/emoji/{code}.svg          анимированная SVG-картинка
GET    /api/v1/emoji/pack.zip            скачать весь набор анимированных эмодзи

GET    /api/v1/users/me/schedule          моё расписание
GET    /api/v1/activities/{id}/registrations        список участников (спец-ID + присутствие, admin)
GET    /api/v1/events/{id}/participants.csv         CSV участников (admin, Excel)
GET    /api/v1/events/{id}/schedule.csv             CSV расписания с загрузкой (admin, Excel)
GET    /api/v1/events/{id}/analytics      аналитика: залы + статистика по дням (admin)
GET    /api/v1/health                     health
GET    /openapi.js                        спецификация API как JS
```

Полный справочник — в Swagger `/docs` и `/openapi.json`.