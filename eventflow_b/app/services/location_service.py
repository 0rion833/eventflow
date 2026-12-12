"""Геопозиция участников: расстояние, согласие и хранение.

Правила:
- координаты отправляет только сам авторизованный участник, записанный на
  мероприятие (организатор и гости — нет);
- запись создаётся только по действию пользователя (кнопка «Поделиться»),
  скрытого сбора нет;
- организатор видит только последние точки людей, записанных на событие;
- старые точки удаляются по TTL `LOCATION_RETENTION_DAYS`;
- пользователь может удалить свои координаты.
"""

import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.ratelimit import hit
from app.models import Activity, Event, LocationPing, Registration, User, UserLocation

EARTH_RADIUS_KM = 6371.0088
# Не чаще одной точки в 20 секунд на пользователя и мероприятие.
MIN_INTERVAL_SECONDS = 20.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние между двумя точками по формуле гаверсинуса (км)."""
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def is_registered(db: Session, user_id: int, event_id: int) -> bool:
    """Есть ли у пользователя активная запись на любую активность события."""
    return (
        db.scalar(
            select(Registration.id)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(
                Registration.user_id == user_id,
                Registration.status == "active",
                Activity.event_id == event_id,
            )
            .limit(1)
        )
        is not None
    )


def cleanup(db: Session) -> None:
    """Удалить точки старше TTL (0 — хранить бессрочно)."""
    days = settings.location_retention_days
    if days <= 0:
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    db.execute(delete(LocationPing).where(LocationPing.created_at < cutoff))


def distance_to_event(event: Event, latitude: float, longitude: float) -> float | None:
    """Расстояние до площадки в км или None, если координаты площадки не заданы."""
    if event.latitude is None or event.longitude is None:
        return None
    return round(haversine_km(event.latitude, event.longitude, latitude, longitude), 3)


def save_ping(
    db: Session,
    user: User,
    event: Event,
    latitude: float,
    longitude: float,
    accuracy: float | None,
) -> tuple[LocationPing, float | None]:
    """Сохранить точку участника (только по его действию)."""
    if not is_registered(db, user.id, event.id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Геопозицию могут отправлять только записанные на мероприятие участники",
        )
    if not hit(f"location:{user.id}:{event.id}", 1, MIN_INTERVAL_SECONDS):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Координаты можно обновлять не чаще раза в {int(MIN_INTERVAL_SECONDS)} секунд.",
            headers={"Retry-After": str(int(MIN_INTERVAL_SECONDS))},
        )
    cleanup(db)
    ping = LocationPing(
        user_id=user.id,
        event_id=event.id,
        latitude=latitude,
        longitude=longitude,
        accuracy=accuracy,
    )
    db.add(ping)
    db.commit()
    db.refresh(ping)
    return ping, distance_to_event(event, latitude, longitude)


def delete_my_pings(db: Session, user: User, event_id: int) -> int:
    """Удалить все свои точки на мероприятии. Возвращает число удалённых."""
    result = db.execute(
        delete(LocationPing).where(
            LocationPing.user_id == user.id,
            LocationPing.event_id == event_id,
        )
    )
    db.commit()
    return int(result.rowcount or 0)


def latest_locations(db: Session, event: Event) -> list[dict]:
    """Последняя точка каждого записанного участника + расстояние до площадки.

    Люди без активной записи в выдачу не попадают, даже если у них остались
    старые точки.
    """
    latest_ids = (
        select(LocationPing.user_id, func.max(LocationPing.id).label("last_id"))
        .where(LocationPing.event_id == event.id)
        .group_by(LocationPing.user_id)
        .subquery()
    )
    rows = db.execute(
        select(LocationPing, User)
        .join(User, User.id == LocationPing.user_id)
        .join(latest_ids, latest_ids.c.last_id == LocationPing.id)
        .where(LocationPing.event_id == event.id)
        .order_by(LocationPing.created_at.desc())
    ).all()

    registered = set(
        db.scalars(
            select(Registration.user_id)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(
                Registration.status == "active",
                Activity.event_id == event.id,
            )
        ).all()
    )

    items: list[dict] = []
    for ping, user in rows:
        if ping.user_id not in registered:
            continue
        items.append(
            {
                "user_id": user.id,
                "public_id": user.public_code or f"ID-{user.id}",
                "full_name": user.full_name or user.username,
                "username": user.username,
                "latitude": ping.latitude,
                "longitude": ping.longitude,
                "accuracy": ping.accuracy,
                "created_at": ping.created_at,
                "distance_km": distance_to_event(event, ping.latitude, ping.longitude),
            }
        )
    return items


# ── «Моя геопозиция» для рекомендаций ──────────────────────────────────

def cleanup_user_locations(db: Session) -> None:
    """Удалить «мои геопозиции» старше TTL (0 — хранить бессрочно)."""
    days = settings.user_location_retention_days
    if days <= 0:
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    db.execute(delete(UserLocation).where(UserLocation.updated_at < cutoff))


def save_user_location(
    db: Session,
    user: User,
    latitude: float,
    longitude: float,
    accuracy: float | None,
) -> UserLocation:
    """Сохранить последнюю геопозицию пользователя (для рекомендаций)."""
    location = db.scalar(select(UserLocation).where(UserLocation.user_id == user.id))
    if location is None:
        location = UserLocation(
            user_id=user.id,
            latitude=latitude,
            longitude=longitude,
            accuracy=accuracy,
        )
        db.add(location)
    else:
        location.latitude = latitude
        location.longitude = longitude
        location.accuracy = accuracy
        location.updated_at = datetime.now(timezone.utc)
    cleanup_user_locations(db)
    db.commit()
    db.refresh(location)
    return location


def get_user_location(db: Session, user: User) -> UserLocation | None:
    return db.scalar(select(UserLocation).where(UserLocation.user_id == user.id))


def delete_user_location(db: Session, user: User) -> int:
    result = db.execute(delete(UserLocation).where(UserLocation.user_id == user.id))
    db.commit()
    return int(result.rowcount or 0)


def nearby_events(db: Session, user: User, limit: int = 10) -> list[tuple[Event, float]]:
    """Ближайшие опубликованные мероприятия от сохранённой геопозиции.

    Координаты пользователя не отдаются наружу: сортировка выполняется на
    сервере, в ответ попадает только расстояние.
    """
    location = get_user_location(db, user)
    if location is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Сначала сохраните геопозицию: без неё рекомендации невозможны.",
        )

    events = db.scalars(
        select(Event).where(
            Event.is_published.is_(True),
            Event.is_private.is_(False),
            Event.latitude.is_not(None),
            Event.longitude.is_not(None),
        )
    ).all()

    now = datetime.now(timezone.utc)
    result: list[tuple[Event, float]] = []
    for event in events:
        ends_at = event.ends_at
        if ends_at.tzinfo is None:
            ends_at = ends_at.replace(tzinfo=timezone.utc)
        if ends_at < now:
            continue
        distance = haversine_km(
            location.latitude, location.longitude, event.latitude, event.longitude
        )
        result.append((event, round(distance, 3)))

    result.sort(key=lambda item: item[1])
    return result[: max(1, min(limit, 50))]
