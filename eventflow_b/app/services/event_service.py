"""Сервис мероприятий: общий код для роутов (без HTTPException-дублирования).

Роуты становятся тонкими: валидация бизнес-правил живёт здесь, а FastAPI-роуты
только разбирают запрос и отдают результат.
"""

from datetime import datetime, timezone
from urllib.parse import quote_plus

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Event, EventStaff, Registration, SCALE_LIMITS, SCALE_NAMES, Activity

# Роли внутри события: владелец управляет всем, менеджер — программой,
# проверяющий — только отмечает присутствие.
EVENT_ROLE_RANK = {"checker": 1, "manager": 2, "owner": 3}


def yandex_maps_url(address: str | None, room: str | None = None) -> str | None:
    """Ссылка на Яндекс.Карты по адресу (кнопка «Показать на карте»).

    Без координат: Яндекс сам находит адрес по тексту. Если указан зал —
    добавляем его к запросу, чтобы метка была точнее.
    """
    if not address or not address.strip():
        return None
    query = address.strip()
    if room:
        query = f"{query}, {room.strip()}"
    return "https://yandex.ru/maps/?text=" + quote_plus(query)


IS_SQLITE = "sqlite" in settings.database_url


def normalize_dt(dt: datetime) -> datetime:
    """Единое представление времени для текущей БД.

    SQLite не хранит часовой пояс — там нужен naive UTC.
    PostgreSQL (timestamptz) наоборот возвращает aware — оставляем aware,
    иначе сравнение naive/aware падает с TypeError.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.replace(tzinfo=None) if IS_SQLITE else dt


def utc_naive(dt: datetime) -> datetime:
    """Совместимое имя: нормализация значения для записи в БД."""
    return normalize_dt(dt)


def need_event(db: Session, event_id: int) -> Event:
    """Вернуть событие или None (роут сам решает, 404 или 403)."""
    return db.get(Event, event_id)


def require_event(db: Session, event_id: int) -> Event:
    """Событие или HTTP 404."""
    event = need_event(db, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    return event


def require_owner(event: Event, user) -> None:
    """Доступ к чужому событию — HTTP 403."""
    if event.organizer_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Не ваше мероприятие")


def is_owner(event: Event, user_id: int) -> bool:
    return event.organizer_id == user_id


def event_role(db: Session, event: Event, user) -> str | None:
    """Роль пользователя в событии: owner, manager, checker или None."""
    if user is None:
        return None
    if event.organizer_id == user.id:
        return "owner"
    staff = db.scalar(
        select(EventStaff).where(
            EventStaff.event_id == event.id,
            EventStaff.user_id == user.id,
        )
    )
    return staff.role if staff is not None else None


def require_event_role(db: Session, event: Event, user, minimum: str) -> str:
    """Проверить роль в событии: owner ≥ manager ≥ checker."""
    role = event_role(db, event, user)
    if role is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нет доступа к этому мероприятию")
    if EVENT_ROLE_RANK[role] < EVENT_ROLE_RANK[minimum]:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Недостаточно прав: нужно быть организатором или менеджером события",
        )
    return role


def require_manager(db: Session, event: Event, user) -> str:
    return require_event_role(db, event, user, "manager")


def require_checker(db: Session, event: Event, user) -> str:
    return require_event_role(db, event, user, "checker")


def scale_limit(event: Event) -> int:
    """Жёсткий лимит участников мероприятия по его масштабу."""
    return SCALE_LIMITS.get(getattr(event, "scale", "small"), SCALE_LIMITS["small"])


def scale_name(event: Event) -> str:
    return SCALE_NAMES.get(getattr(event, "scale", "small"), SCALE_NAMES["small"])


def require_organizer_plus(user) -> None:
    """Гигантские мероприятия (10 000) — только для организатор+.

    Флаг выдаёт исключительно локальная админка на 127.0.0.1, поэтому
    «повысить себя» через публичный API или регистрацию нельзя.
    """
    if not getattr(user, "organizer_plus", False):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Для гигантского мероприятия нужен статус «Организатор+». "
            "Его выдаёт администратор через локальную админку.",
        )


def check_scale_allowed(event_scale: str, user) -> None:
    """Проверить право создать/перевести мероприятие в выбранный масштаб."""
    if event_scale not in SCALE_LIMITS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Неизвестный масштаб мероприятия")
    if event_scale == "huge":
        require_organizer_plus(user)


def event_registered_users(db: Session, event_id: int) -> int:
    """Сколько уникальных людей записалось на мероприятие (не записей)."""
    return int(
        db.scalar(
            select(func.count(func.distinct(Registration.user_id)))
            .select_from(Registration)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(Activity.event_id == event_id, Registration.status == "active")
        )
        or 0
    )


def can_view_event(db: Session, event: Event, user, access_token: str | None, verify_token) -> bool:
    """Правила видимости: закрытые — команде события или по токену.

    К команде относятся владелец, менеджеры и проверяющие (EventStaff):
    иначе назначенные помощники не могли бы работать с закрытым мероприятием.

    Важно: роль admin сама по себе НЕ открывает приватное событие. Регистрация
    организатора открыта по умолчанию, и если бы любой админ видел чужие
    закрытые события по id — это была бы утечка приватности. Видит только
    команда события (владелец/менеджер/проверяющий) или гость по токену-приглашению.
    """
    if event.is_private:
        if user is not None and (event.organizer_id == user.id or event_role(db, event, user)):
            return True
        return bool(access_token) and verify_token(event.id, access_token)
    return event.is_published