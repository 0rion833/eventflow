"""Сервис Assistant Tools: токены ИИ, RBAC-проверки, поиск и создание мероприятий.

Безопасность:
- ИИ-клиент работает по собственному JWT роли "assistant". Токен содержит
  `scope` (events:read / events:write), который задаёт бэкенд при выдаче.
  Модель НЕ может сама получить себе write: для этого нужен secret_key.
- `role` в теле запроса — только подсказка для контекста; доступ решает
  scope токена. Даже если ИИ пришлёт правильную роль, без scope она ничего
  не даст.
- ИИ видит ТОЛЬКО мероприятия: ответ не содержит организаторов-пользователей
  (email/username/пароли) и личных записей. Поиск идёт только по
  опубликованным событиям.
- Создание мероприятий привязывается к сервисному аккаунту (`@assistant`),
  который заводится при первом обращении; владельца из тела запроса
  сервер игнорирует.
"""

from datetime import datetime, timedelta, timezone
import re
import secrets
import time

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_service_token, decode_service_token
from app.models import Event, User
from app.schemas.assistant import (
    ASSISTANT_ROLES,
    SCOPE_READ,
    SCOPE_WRITE,
    AssistantCreateRequest,
    AssistantEventItem,
    AssistantSearchRequest,
)

# Логин сервисного аккаунта ИИ (невидим в списках пользователей сайта).
ASSISTANT_USERNAME = "@assistant"
ASSISTANT_PASSWORD_PLACEHOLDER = "!"  # пароль не нужен: вход только по токену ИИ


class ServiceToken:
    """Распарсенный токен ИИ: роль, scope, id сервисного пользователя."""

    def __init__(self, subject: int, role: str, scopes: list[str]):
        self.subject = subject
        self.role = role
        self.scopes = scopes

    def has_write(self) -> bool:
        return SCOPE_WRITE in self.scopes


def issue_token(role: str, ttl_minutes: int | None = None) -> tuple[str, datetime, str]:
    """Выдать токен ИИ. Роль берётся из параметра (проверяется в роуте).

    Возвращает (токен, срок действия, jti) — jti нужен для точечного отзыва.
    """
    if role not in ASSISTANT_ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Недопустимая роль")
    scopes = [SCOPE_READ]
    if role in ("organizer",):
        scopes.append(SCOPE_WRITE)
    ttl = ttl_minutes or settings.assistant_token_ttl_minutes
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl)
    jti = secrets.token_hex(8)
    token = create_service_token(
        subject=0, role=role, scopes=scopes, expires_at=expires_at, jti=jti
    )
    return token, expires_at, jti


# Отзыв токенов: точечно по jti или все сразу (до времени revoke).
_revoked_jtis: set[str] = set()
_revoked_before: float = 0.0


def revoke(jti: str | None = None) -> str:
    """Отозвать один токен по jti или все выданные до текущего момента."""
    global _revoked_before
    if jti:
        _revoked_jtis.add(jti)
        return jti
    _revoked_before = time.time()
    return "all"


def reset_revocations() -> None:
    """Сбросить список отзыва (используется в тестах)."""
    global _revoked_before
    _revoked_jtis.clear()
    _revoked_before = 0.0


def _is_revoked(data: dict) -> bool:
    jti = data.get("jti")
    if jti and jti in _revoked_jtis:
        return True
    iat = data.get("iat")
    if _revoked_before and isinstance(iat, (int, float)) and iat <= _revoked_before:
        return True
    return False


def require_service_token(token: str) -> ServiceToken:
    """Проверить токен ИИ. Успех — вернуть ServiceToken, иначе 401/403.

    Токен подписан тем же secret_key, что и пользовательские JWT, но с
    отдельным типом (`role="assistant"`). Пользовательские токены сюда не
    подойдут: они не содержат assistant-scope и будут отклонены.
    """
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется токен ИИ")
    data = decode_service_token(token)
    if data is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный или истёкший токен ИИ")
    if _is_revoked(data):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Токен ИИ отозван")
    scopes = list(data.get("scope") or [])
    if SCOPE_READ not in scopes:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Токен ИИ не имеет прав на чтение мероприятий")
    role = data.get("ai_role") or "participant"
    subject = data.get("sub") or 0
    return ServiceToken(subject=int(subject), role=role, scopes=scopes)


def require_write(st: ServiceToken) -> None:
    """Только для токена с events:write (роль организатора ИИ)."""
    if not st.has_write():
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Токен ИИ не имеет прав на создание мероприятий (нужен scope events:write)",
        )


def assistant_user(db: Session) -> User:
    """Сервисный пользователь ИИ (создаёт при первом обращении)."""
    user = db.scalar(select(User).where(User.username == ASSISTANT_USERNAME))
    if user is not None:
        return user
    code = f"AI-{abs(hash(ASSISTANT_USERNAME)) % 10000:04d}"
    user = User(
        username=ASSISTANT_USERNAME,
        email=f"{ASSISTANT_USERNAME[1:]}@eventflow.local",
        full_name="ИИ-ассистент",
        public_code=code,
        password_hash=ASSISTANT_PASSWORD_PLACEHOLDER,
        role="admin",  # управляет мероприятиями как организатор
    )
    db.add(user)
    try:
        db.commit()
    except Exception:
        db.rollback()
        user = db.scalar(select(User).where(User.username == ASSISTANT_USERNAME))
    db.refresh(user)
    return user


# ── Поиск ────────────────────────────────────────────────────────────────

_TOKENS_RE = None


def _norm_words(text: str) -> list[str]:
    import re

    global _TOKENS_RE
    if _TOKENS_RE is None:
        _TOKENS_RE = re.compile(r"[\wа-яё\-]+", re.IGNORECASE)
    words = _TOKENS_RE.findall(text.lower())
    # Стоп-слова, которые не ищем: «мероприятие», «найди», «по», «в» и т.п.
    stop = {
        "мероприятие", "мероприятия", "мероприятий", "найди", "найти", "найдите",
        "по", "в", "во", "и", "с", "со", "из", "для", "про", "который", "которые",
        "какие", "есть", "будут", "пожалуйста",
    }
    return [w for w in words if w not in stop and len(w) >= 3]


def _city_from_event(event: Event) -> str | None:
    """Город из адреса: берём часть до первой запятой / улицы, нормализуем.

    Простое эвристическое определение, достаточное для демо: если в адресе
    есть «г. Казань», «Казань, ул. …», «Республика Татарстан, Казань» — вернём
    Казань. Не пытаемся делать геокодер.
    """
    import re

    addr = (event.address or "").strip()
    if not addr:
        return None
    low = addr.lower()
    m = re.search(r"(?:г\.?\s*|город\s+|городе\s+)?([а-яё]{4,})", low)
    if not m:
        return None
    candidate = m.group(1).capitalize()
    # Если первая часть — «Республика», пропускаем её как регион.
    if candidate.lower() in ("республика", "область", "край", "округ", "город"):
        m2 = re.search(r"([а-яё]{4,})", low[m.end():])
        candidate = m2.group(1).capitalize() if m2 else candidate
    return candidate


def _title_matches(title: str, word: str) -> bool:
    """Морфологическое совпадение слова в названии.

    «программирование» должно находить «программированию», «программирований»:
    сравниваем общий префикс. Берём первые 6 символов искомого (достаточно,
    чтобы не путать «прог» и «прос»), и проверяем, что токен названия
    начинается с этого префикса (или наоборот).
    """
    needle = (word or "").lower().strip()
    if len(needle) < 3:
        return False
    prefix = needle[:6]
    low = title.lower()
    for token in re.findall(r"[\wа-яё\-]+", low):
        if token.startswith(prefix) or prefix.startswith(token[:6]):
            return True
    return False


def search_events(db: Session, body: AssistantSearchRequest) -> dict:
    """Поиск публичных мероприятий по названию и городу.

    Возвращает только те публикации, которые видит гость: is_published=True и
    не приватные. Ищем по префиксу слова (морфология) в названии и по городу
    в адресе: «казань» находится в «Казань, ул. Баумана», «программирование» —
    в «по программированию».
    """
    query = (body.query or "").strip()
    city = (body.city or "").strip().lower()
    words = _norm_words(query)
    limit = body.limit
    offset = body.offset

    # Базовый фильтр: только опубликованное и не приватное.
    filters = [Event.is_published.is_(True), Event.is_private.is_(False)]

    # Сначала тянем кандидатов (маленький лимит lookahead), потом фильтруем
    # префиксно в Python — так морфология работает, а SQL остаётся простым.
    candidates = db.scalars(
        select(Event).where(Event.is_published.is_(True), Event.is_private.is_(False))
        .order_by(Event.starts_at)
        .limit(settings.assistant_search_max_lookahead)
    ).all()

    city_word = None
    if city:
        city_word = city
    elif any(w in ("казань", "казани", "москва", "москве", "спб", "питер") for w in words):
        city_word = next(
            (w for w in words if w in ("казань", "казани", "москва", "москве", "спб", "питер")), None
        )
    # «в казани» — запрос по городу тоже падает на слово «казани».
    if not city_word:
        for w in words:
            for c in ("казань", "казани", "москва", "москве", "спб", "питер"):
                if w.startswith(c[:3]) and c.startswith(w[:3]):
                    city_word = c
                    break
            if city_word:
                break

    matched = []
    for e in candidates:
        title = e.title or ""
        addr = e.address or ""
        score = 0
        if city_word:
            c = city_word[:3]
            if c in addr.lower():
                score += 3
        for w in words:
            if _title_matches(title, w):
                score += 2
        if score > 0:
            matched.append((score, e))
    matched.sort(key=lambda x: (-x[0], x[1].starts_at))
    selected = [e for _, e in matched[offset : offset + limit]]
    total = len(matched)

    items = []
    for e in selected:
        items.append(
            AssistantEventItem(
                id=e.id,
                title=e.title,
                description=e.description,
                address=e.address,
                city=_city_from_event(e),
                starts_at=e.starts_at,
                ends_at=e.ends_at,
                is_private=e.is_private,
                scale_name=_scale_name(e.scale),
                registered_users=_registered_users(db, e.id),
                url=f"/#/event/{e.id}",
            )
        )
    return {"total": total, "items": items, "query": query}


def _scale_name(scale: str) -> str:
    from app.models import SCALE_NAMES

    return SCALE_NAMES.get(scale, scale)


def _registered_users(db: Session, event_id: int) -> int:
    from app.models import Registration, Activity

    return int(
        db.scalar(
            select(func.count(func.distinct(Registration.user_id)))
            .select_from(Registration)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(Activity.event_id == event_id, Registration.status == "active")
        )
        or 0
    )


def create_event(db: Session, body: AssistantCreateRequest) -> AssistantEventItem:
    """Создать мероприятие от имени сервисного аккаунта ИИ.

    Вызывается ТОЛЬКО после require_write(st): организатор-скоуп токена.
    `address`: если передан только `city`, пишем город в address.
    """
    if body.starts_at >= body.ends_at:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Дата начала раньше даты окончания"
        )
    if body.scale not in ("small", "large", "huge"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Недопустимый масштаб")
    user = assistant_user(db)
    address = (body.address or "").strip()
    if not address and body.city:
        address = f"{body.city.strip()}"
    event = Event(
        organizer_id=user.id,
        title=body.title.strip(),
        description=body.description,
        address=address or None,
        starts_at=_to_naive(body.starts_at),
        ends_at=_to_naive(body.ends_at),
        is_private=body.is_private,
        is_published=body.is_published,
        scale=body.scale,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return AssistantEventItem(
        id=event.id,
        title=event.title,
        description=event.description,
        address=event.address,
        city=_city_from_event(event),
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        is_private=event.is_private,
        scale_name=_scale_name(event.scale),
        registered_users=0,
        url=f"/#/event/{event.id}",
    )


def _to_naive(dt: datetime) -> datetime:
    """Для SQLite храним naive UTC (как в остальном коде)."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt