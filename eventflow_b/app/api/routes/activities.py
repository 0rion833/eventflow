"""Активности: расписание мероприятия, проверка пересечений зала и лимитов."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_user
from app.core.security import verify_event_access_token
from app.services.reg_service import (
    active_registered_count,
    activity_read,
    room_busy,
    user_conflict,
)
from app.services.event_service import (
    can_view_event,
    require_event,
    require_manager,
    scale_limit,
    utc_naive,
)
from app.models import Activity, Event, Room
from app.schemas.events import ActivityCreate, ActivityRead, ActivityUpdate

router = APIRouter(prefix="/events/{event_id}/activities", tags=["activities"])


@router.get("", response_model=list[ActivityRead])
def list_activities(
    event_id: int,
    user=Depends(get_optional_user),
    access_token: str | None = Depends(get_event_access_token),
    db: Session = Depends(get_db),
):
    """Расписание мероприятия (группировка по дням делает фронт на фронте)."""
    event = require_event(db, event_id)
    if not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    acts = db.scalars(select(Activity).where(Activity.event_id == event_id).order_by(Activity.starts_at)).all()
    return [activity_read(db, a) for a in acts]


@router.post("", response_model=ActivityRead, status_code=status.HTTP_201_CREATED)
def create_activity(event_id: int, body: ActivityCreate, user=Depends(require_user), db: Session = Depends(get_db)):
    event = require_event(db, event_id)
    require_manager(db, event, user)

    if body.starts_at >= body.ends_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Время начала раньше окончания")
    starts_at = utc_naive(body.starts_at)
    ends_at = utc_naive(body.ends_at)
    if not (event.starts_at <= starts_at and ends_at <= event.ends_at):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Активность вне границ мероприятия")

    # Потолок задаёт масштаб мероприятия: small 120 / large 500 / huge 10 000.
    max_capacity = scale_limit(event)
    capacity = body.capacity if body.capacity is not None else max_capacity

    # Если задано свободное место, зал не нужен: это просто текст для участников.
    room_id = None if body.place else body.room_id

    # Вместимость активности ≤ вместимости зала (если зал выбран)
    room = None
    if room_id is not None:
        room = db.get(Room, room_id)
        if room is None or room.event_id != event_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Зал не из этого мероприятия")
        max_capacity = min(max_capacity, room.capacity)
        if body.capacity is None:
            capacity = max_capacity
        if capacity > room.capacity:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Вместимость активности не больше зала ({room.capacity})",
            )
        if room_busy(db, room.id, starts_at, ends_at):
            raise HTTPException(status.HTTP_409_CONFLICT, "Зал занят в это время")

    if capacity > max_capacity:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Для этого масштаба мероприятия максимум {max_capacity} мест",
        )

    act = Activity(
        event_id=event_id,
        room_id=room_id,
        title=body.title,
        description=body.description,
        place=body.place,
        starts_at=starts_at,
        ends_at=ends_at,
        capacity=capacity,
    )
    db.add(act)
    db.commit()
    db.refresh(act)
    return activity_read(db, act)


@router.patch("/{activity_id}", response_model=ActivityRead)
def update_activity(
    event_id: int,
    activity_id: int,
    body: ActivityUpdate,
    user=Depends(require_user),
    db: Session = Depends(get_db),
):
    """Изменить название, описание или вместимость без переноса.

    Вместимость нельзя опустить ниже числа уже записанных и поднять выше
    зала и лимита масштаба мероприятия.
    """
    event = require_event(db, event_id)
    require_manager(db, event, user)
    act = db.get(Activity, activity_id)
    if act is None or act.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")

    payload = body.model_dump(exclude_unset=True)
    if payload.get("capacity") is not None:
        limit = scale_limit(event)
        if act.room_id is not None:
            room = db.get(Room, act.room_id)
            if room is not None:
                limit = min(limit, room.capacity)
        taken = active_registered_count(db, act.id)
        if payload["capacity"] < taken:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Уже записано {taken} участников — меньше сделать нельзя",
            )
        if payload["capacity"] > limit:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Максимум для этой активности — {limit} мест",
            )
        act.capacity = payload["capacity"]

    for field in ("title", "description", "place"):
        if field in payload:
            setattr(act, field, payload[field])

    db.commit()
    db.refresh(act)
    return activity_read(db, act)


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(
    event_id: int,
    activity_id: int,
    user=Depends(require_user),
    db: Session = Depends(get_db),
):
    """Удалить активность вместе с записями, очередью и реакциями."""
    event = require_event(db, event_id)
    require_manager(db, event, user)
    act = db.get(Activity, activity_id)
    if act is None or act.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")
    db.delete(act)
    db.commit()


@router.post("/{activity_id}/move")
def move_activity(
    event_id: int,
    activity_id: int,
    room_id: int | None = None,
    place: str | None = None,
    starts_at: str | None = None,
    ends_at: str | None = None,
    user=Depends(require_user),
    db: Session = Depends(get_db),
):
    """Перенос активности: новое место и время (конфликты у записавшихся)."""
    event = require_event(db, event_id)
    require_manager(db, event, user)
    act = db.get(Activity, activity_id)
    if act is None or act.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")

    # Если пришло свободное место — зал отвязываем, он больше не нужен.
    place_given = place is not None
    new_room = None if place_given else (act.room_id if room_id is None else room_id)

    def _parse_time(value: str | None, fallback: datetime) -> datetime:
        if value is None:
            return utc_naive(fallback)
        try:
            return utc_naive(datetime.fromisoformat(value))
        except ValueError:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Время в формате ISO-8601, например 2026-12-01T11:00",
            )

    new_start = _parse_time(starts_at, act.starts_at)
    new_end = _parse_time(ends_at, act.ends_at)

    if new_start >= new_end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Время противоречиво")
    if not (event.starts_at <= new_start and new_end <= event.ends_at):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Перенос выводит активность за границы мероприятия",
        )
    if new_room is not None:
        room = db.get(Room, new_room)
        if room is None or room.event_id != event_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Зал не из этого мероприятия")
        if act.capacity > room.capacity:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Вместимость активности больше зала ({room.capacity})",
            )
        if room_busy(db, new_room, new_start, new_end, exclude_activity_id=act.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "Зал занят в это время")

    # Конфликты у записавшихся участников: каждый участник не должен получить пересечение.
    # Внутренние id наружу не отдаём — только названия активностей, с которыми конфликт.
    clashes: list[str] = []
    for reg in act.registrations:
        if reg.status != "active":
            continue
        clash = user_conflict(db, reg.user_id, new_start, new_end)
        if clash is not None and clash.title not in clashes:
            clashes.append(clash.title)
    if clashes:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Перенос невозможен: у записавшихся пересечение с «{clashes[0]}». "
            "Выберите другое время или сначала отмените эти записи.",
        )

    act.room_id = new_room
    if place_given:
        act.place = place
    act.starts_at = new_start
    act.ends_at = new_end
    db.commit()
    db.refresh(act)
    return activity_read(db, act)