# EventFlow — журнал изменений

Документ фиксирует, что и в каких файлах менялось в ходе доработки проекта.
Отдельный разбор QR-механики — в [QR.md](./QR.md).

## Стек

**Бэкенд**
- Python 3.13, FastAPI, Uvicorn.
- SQLAlchemy 2 (синхронный), Alembic, Pydantic v2.
- SQLite (WAL, `busy_timeout`) или PostgreSQL (`pg8000`, `PG_SCHEMA`).
- PyJWT (HS256), PBKDF2-SHA256 (200k), QR через `qrcode`/SVG.
- Тесты: pytest + httpx — 75 тестов.

**Фронтенд**
- React 18, TypeScript (strict, `noUnusedLocals`), Vite 5.
- React Router 6, `HashRouter`.
- Своя CSS-дизайн-система «EventFlow Purple», без CSS-фреймворков.
- Тесты: vitest; обязательный гейт — `npm run build` (`tsc -b && vite build`).

**Статика**
- `static/vendor/fluent/` — анимированные WebP Microsoft Fluent (1566 файлов).
- `static/vendor/gemoji/` — канон кодов и символов эмодзи.
- `static/emoji/` — сгенерированные SVG и `inline/`.
- `static/uploads/avatars/` — загруженные аватары (создаётся в рантайме).

## Бэкенд

| Файл | Что сделано |
|---|---|
| `app/api/routes/blocks.py` | `block_to_activity` теперь проверяет занятость зала (`room_busy`) и границы мероприятия. Раньше из блока можно было создать вторую активность в том же зале в то же время. |
| `app/api/routes/activities.py` | `move_activity` проверяет, что новый интервал не выходит за даты мероприятия. Текст ошибки при конфликте участников больше не содержит внутренний `user_id` — показывается название активности, с которой пересечение. |
| `app/api/routes/events.py` | Новый эндпоинт `POST /api/v1/events/{event_id}/import/ics`. Импортирует программу из iCalendar, ищет зал по `LOCATION`, пропускает события вне дат мероприятия и при занятом зале, возвращает `created` и `skipped` с причинами. |
| `app/services/ics_service.py` | Новый модуль. Минимальный парсер iCalendar без внешних зависимостей: `VEVENT`, `SUMMARY`, `DESCRIPTION`, `LOCATION`, `DTSTART`, `DTEND`, `DURATION`, развёртывание свёрнутых строк, unescape, `TZID`/`Z` → локальное «настенное» время, лимит 200 событий. |
| `app/schemas/events.py` | Добавлена схема `IcsImportRequest` (текст `.ics`, до 1 МБ). |
| `app/main.py` | Логи дублируются в `data/server.log` через `RotatingFileHandler` (2 МБ × 3 файла). Файл нужен локальной админке. |
| `app/local_admin.py` | Новый эндпоинт `GET /api/logs?lines=…` (только с локальным ключом) и панель «Логи» в HTML-админке: последние строки лога бэкенда. |
| `app/api/routes/auth.py` | Новый эндпоинт `POST /api/v1/auth/me/avatar`. Принимает data-URL, проверяет MIME и сигнатуру PNG/JPEG/WebP, ограничивает 400 КБ, сохраняет в `static/uploads/avatars/` и записывает URL в профиль. |
| `app/schemas/auth.py` | Добавлена схема `AvatarUpload`. |
| `app/models/entities.py` | Новые таблицы: `event_staff` (роли `manager`/`checker`, CHECK и UNIQUE), `teams` (название уникально в событии, код уникален), `team_members` (один человек — одна команда в событии). Поле `events.teams_enabled`. |
| `alembic/versions/a7d3f9c1b2e4_event_staff_and_teams.py` | Миграция новых таблиц и флага `teams_enabled`. |
| `app/services/event_service.py` | `event_role`, `require_event_role`, `require_manager`, `require_checker`: владелец ≥ manager ≥ checker. Помощники видят событие в `/events/mine` с полем `my_role`. |
| `app/api/routes/staff.py` | Новый роутер `/events/{id}/staff`: список, добавление по e-mail, смена роли, удаление. Только владелец. |
| `app/api/routes/teams.py` | Новый роутер `/events/{id}/teams`: список, создание, вступление по коду, выход и удаление команды. Только участники с активной записью; команда события не участвует. |
| `app/api/routes/activities.py`, `blocks.py`, `rooms.py`, `analytics.py` | Проверка `require_manager` вместо «только admin»: менеджер события управляет программой, залами, блоками и смотрит аналитику. |
| `app/api/routes/events.py` | Импорт `.ics`, копирование дня и CSV доступны менеджеру; `/events/mine` возвращает и события, где пользователь помощник. |
| `app/api/routes/registrations.py` | QR-вход (`checker`), список участников и CSV (`manager`) вместо «только admin»; команда события не записывается на свои активности. |
| `app/schemas/events.py` | `StaffCreate/StaffUpdate/StaffRead`, `TeamCreate/TeamJoin/TeamMemberRead/TeamRead`, поля `EventRead.teams_enabled`/`my_role`, `EventUpdate.teams_enabled`. |

## Фронтенд

| Файл | Что сделано |
|---|---|
| `src/api/types.ts` | `LIGHT_EMOJI` сокращён до 8 символов (🔥 ❤️ 👍 🎉 😂 👏 🚀 ✅), добавлен `LIGHT_EMOJI_CODES` (код → файл Fluent) и тип `IcsImportResult`. |
| `src/api/client.ts` | Методы `importIcs(eventId, ics)` и `uploadAvatar(dataUrl)`. |
| `src/lib/emoji.ts` | Новый модуль: `emojiCode`, `animatedEmojiUrl`, `fallbackEmojiUrl`, `splitByEmoji`. Анимированная картинка берётся из `/static/vendor/fluent/<code>.webp`, запасная — `/api/v1/emoji/<code>.svg`. |
| `src/components/Comments.tsx` | Компонент `CommentText`: эмодзи в тексте комментария заменяются анимированными картинками. Исправлен баг: комментарий из одного эмодзи раньше оставался статичным. Кнопки быстрых эмодзи тоже анимированные. |
| `src/components/Reactions.tsx` | Четыре реакции рисуются анимированными Fluent-картинками с откатом на SVG. |
| `src/components/EmojiPicker.tsx` | По умолчанию пикер показывает только лёгкий набор; полный каталог — через поиск. |
| `src/components/AmbientBackground.tsx` | Новые режимы фона: `bubbles`, `stars`, `campfire`. Тёплая палитра для костра, сглаженные звёзды на холсте 480×270 с фиолетово-малиновой туманностью. |
| `src/components/Shell.tsx` | Каркас переписан: постоянное боковое меню на десктопе, компактная верхняя панель с бургером на телефоне. Ссылка «API (Swagger)» убрана из подвала. |
| `src/components/Icons.tsx` | Добавлена иконка `IconUpload`. |
| `src/pages/EventPage.tsx` | Блоки плана дня (обед, регистрация, открытие) снова видны в расписании участника — как ориентиры по времени, без записи и мест. Пометка «каркас дня» заменена типом блока. Кнопки «QR-билет» убраны из каждой строки: билет один. |
| `src/pages/EventManage.tsx` | В «Плане дня» появилась кнопка «Импорт .ics»: файл читается в браузере и отправляется на бэкенд, результат показывается тостом. |
| `src/pages/ProfilePage.tsx` | Панель «Тема оформления» (5 тем) и загрузка аватара файлом: фото уменьшается до 256×256 в canvas и отправляется на сервер. |
| `src/state/theme.ts` | Новый модуль: темы `violet`, `ocean`, `cosmos`, `pixel`, `campfire`, сохранение в `localStorage`, применение `data-theme` и автоматический выбор фона. |
| `src/state/backdrop.ts` | Добавлены режимы `campfire`, `bubbles`, `stars` и подписи к ним. |
| `src/main.tsx` | Тема применяется до первого рендера, чтобы не мигало дефолтными цветами. |
| `src/styles/global.css` | Темы через `html[data-theme=…]`, боковая навигация и мобильная панель, стили пузырей и звёзд, встроенные эмодзи в комментариях, мягкая маска и выравнивание огня по нижнему краю. |
| `src/api/types.ts` | Типы `EventStaffMember`, `TeamMember`, `Team`; поля `EventItem.teams_enabled` и `my_role`. |
| `src/api/client.ts` | Методы `staff`, `addStaff`, `updateStaff`, `removeStaff`, `teams`, `createTeam`, `joinTeam`, `leaveTeam`. |
| `src/components/TeamsPanel.tsx` | Новый блок на странице события: своя команда с кодом и составом, создание, вступление по коду, выход и список команд. |
| `src/pages/EventManage.tsx` | Новая вкладка «Команда»: помощники, добавление по e-mail, смена роли, удаление. В настройках — переключатель «Команды участников». |
| `src/pages/EventPage.tsx` | Вкладка «Команда» для организатора и блок команд для участников при включённом `teams_enabled`. |

## Что не менялось

- Ядро регистраций (`app/services/reg_service.py`): пересечения, лимиты, лист ожидания, промоушен.
- JWT, PBKDF2, rate limit, заголовки безопасности.
- Схема БД расширяется только миграцией `a7d3f9c1b2e4` — остальные таблицы не менялись.
- Правила пересечений, лимиты и лист ожидания в `app/services/reg_service.py`.

## Проверки

```powershell
# бэкенд
.venv313\Scripts\python.exe -m pytest tests -q     # 75 passed

# фронтенд
cd front
npm run build                                       # tsc -b + vite build
```

## Запуск

```powershell
python run.py
```

- Сайт: `http://127.0.0.1:8080`
- API: `http://127.0.0.1:8000/api/v1/health`
- Локальная админка: `http://127.0.0.1:12000/`
- Ключ админки: `data/local_admin.key` (или переменная `LOCAL_ADMIN_KEY`)
- Лог бэкенда: `data/server.log`
