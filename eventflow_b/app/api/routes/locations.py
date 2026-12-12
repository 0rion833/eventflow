"""Геопозиция участников: отправка по согласию и сводка для организатора.

- отправить/удалить точку может только авторизованный участник;
- отправлять может только записанный на мероприятие (проверка в сервисе);
- смотреть сводку — только владелец/менеджер события;
- никакого фонового сбора: точка появляется лишь после нажатия кнопки.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user
from app.core.async_utils import in_thread
from app.core.config import settings
from app.models import User
from app.schemas.location import (
    EventLocations,
    LocationShare,
    LocationShareResult,
    NearbyEventItem,
    NearbyEvents,
    UserLocationRead,
)
from app.services import location_service
from app.services.event_service import require_event, require_manager

router = APIRouter(prefix="/events", tags=["locations"])
me_router = APIRouter(prefix="/users/me", tags=["location"])


@router.post("/{event_id}/location", response_model=LocationShareResult)
async def share_location(
    event_id: int,
    body: LocationShare,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Сохранить свою геопозицию (только для записанных на мероприятие)."""
    event = require_event(db, event_id)
    ping, distance = await in_thread(
        location_service.save_ping,
        db,
        user,
        event,
        body.latitude,
        body.longitude,
        body.accuracy,
    )
    return LocationShareResult(
        event_id=event.id,
        latitude=ping.latitude,
        longitude=ping.longitude,
        accuracy=ping.accuracy,
        created_at=ping.created_at,
        distance_km=distance,
        event_latitude=event.latitude,
        event_longitude=event.longitude,
    )


@router.delete("/{event_id}/location", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Удалить все свои точки на этом мероприятии."""
    location_service.delete_my_pings(db, user, event_id)


@router.get("/{event_id}/locations", response_model=EventLocations)
async def event_locations(
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Последние точки записанных участников + расстояние до площадки.

    Доступно только владельцу и менеджерам события.
    """
    event = require_event(db, event_id)
    require_manager(db, event, user)
    items = await in_thread(location_service.latest_locations, db, event)
    return EventLocations(
        event_id=event.id,
        latitude=event.latitude,
        longitude=event.longitude,
        retention_days=settings.location_retention_days,
        items=items,
    )


# ── «Моя геопозиция» для рекомендаций ──────────────────────────────────

@me_router.put("/location", response_model=UserLocationRead)
async def save_my_location(
    body: LocationShare,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Сохранить свою геопозицию для подбора ближайших мероприятий."""
    location = await in_thread(
        location_service.save_user_location,
        db,
        user,
        body.latitude,
        body.longitude,
        body.accuracy,
    )
    return UserLocationRead(
        latitude=location.latitude,
        longitude=location.longitude,
        accuracy=location.accuracy,
        updated_at=location.updated_at,
    )


@me_router.get("/location", response_model=UserLocationRead)
def get_my_location(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Своя сохранённая геопозиция (другим пользователям недоступна)."""
    location = location_service.get_user_location(db, user)
    if location is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Геопозиция ещё не сохранена")
    return UserLocationRead(
        latitude=location.latitude,
        longitude=location.longitude,
        accuracy=location.accuracy,
        updated_at=location.updated_at,
    )


@me_router.delete("/location", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_location(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Забыть свою геопозицию (рекомендации перестанут её использовать)."""
    location_service.delete_user_location(db, user)


@router.get("/nearby", response_model=NearbyEvents)
async def nearby_events(
    limit: int = 10,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Ближайшие опубликованные мероприятия от сохранённой геопозиции.

    Координаты пользователя наружу не отдаются — только расстояние.
    """
    location = location_service.get_user_location(db, user)
    if location is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Сначала сохраните геопозицию: без неё рекомендации невозможны.",
        )
    rows = await in_thread(location_service.nearby_events, db, user, limit)
    return NearbyEvents(
        origin_latitude=location.latitude,
        origin_longitude=location.longitude,
        items=[
            NearbyEventItem(
                id=event.id,
                title=event.title,
                address=event.address,
                starts_at=event.starts_at,
                ends_at=event.ends_at,
                url=f"/#/event/{event.id}",
                distance_km=distance,
            )
            for event, distance in rows
        ],
    )
