"""Залы: CRUD с лимитами типов залов (защита от «999999999 мест»)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_user
from app.core.security import verify_event_access_token
from app.models import Activity, Event, Room, VENUE_LIMITS
from app.schemas.events import RoomCreate, RoomRead
from app.services.event_service import can_view_event, require_event, require_manager, scale_limit

router = APIRouter(prefix="/events/{event_id}/rooms", tags=["rooms"])


@router.get("", response_model=list[RoomRead])
def list_rooms(
    event_id: int,
    user=Depends(get_optional_user),
    access_token: str | None = Depends(get_event_access_token),
    db: Session = Depends(get_db),
):
    event = require_event(db, event_id)
    if not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    rooms = db.scalars(select(Room).where(Room.event_id == event_id).order_by(Room.name)).all()
    return rooms


@router.post("", response_model=RoomRead, status_code=status.HTTP_201_CREATED)
def create_room(event_id: int, body: RoomCreate, user=Depends(require_user), db: Session = Depends(get_db)):
    event = require_event(db, event_id)
    require_manager(db, event, user)

    # Лимит зала ограничен и типом площадки, и масштабом мероприятия:
    # организатор не вводит места вручную, сервер сам держит рамку.
    limit = min(VENUE_LIMITS.get(body.venue_type, VENUE_LIMITS["auditorium"]), scale_limit(event))
    if body.capacity is not None and not (1 <= body.capacity <= limit):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Вместимость для типа «{body.venue_type}» должна быть 1..{limit} "
            f"(масштаб мероприятия — {scale_limit(event)})",
        )
    capacity = body.capacity if body.capacity is not None else limit

    duplicate = db.scalar(select(Room).where(Room.event_id == event_id, Room.name == body.name))
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "Зал с таким именем уже есть")

    room = Room(
        event_id=event_id,
        name=body.name,
        venue_type=body.venue_type,
        floor=(body.floor or "").strip() or None,
        capacity=capacity,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.patch("/{room_id}", response_model=RoomRead)
def update_room(
    event_id: int,
    room_id: int,
    name: str | None = None,
    capacity: int | None = None,
    floor: str | None = None,
    user=Depends(require_user),
    db: Session = Depends(get_db),
):
    event = require_event(db, event_id)
    require_manager(db, event, user)
    room = db.get(Room, room_id)
    if room is None or room.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Зал не найден")

    if capacity is not None:
        limit = min(VENUE_LIMITS.get(room.venue_type, VENUE_LIMITS["auditorium"]), scale_limit(event))
        if not (1 <= capacity <= limit):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Вместимость 1..{limit}")
        # Нельзя уменьшить ниже уже назначенного числа мест на активностях
        max_need = db.scalar(select(Activity.capacity).where(Activity.room_id == room_id, Activity.capacity > capacity))
        if max_need is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Снизить нельзя: есть активность с большей вместимостью")
        room.capacity = capacity
    if name is not None:
        room.name = name
    if floor is not None:
        room.floor = floor.strip() or None
    db.commit()
    db.refresh(room)
    return room


@router.delete("/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(event_id: int, room_id: int, user=Depends(require_user), db: Session = Depends(get_db)):
    event = require_event(db, event_id)
    require_manager(db, event, user)
    room = db.get(Room, room_id)
    if room is None or room.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Зал не найден")
    has_activities = db.scalar(select(Activity.id).where(Activity.room_id == room_id))
    if has_activities is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "В зале есть активности — сначала удалите их")
    db.delete(room)
    db.commit()