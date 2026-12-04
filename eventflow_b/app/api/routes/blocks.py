"""План дня мероприятия (для организатора): блоки-каркас и пресеты.

Блок — не запись на активность, а «скелет дня»: 09:00 регистрация,
10:00 открытие, 13:00 обед, 17:00 закрытие. Участник видит блоки в общем
расписании дня рядом с активностями (см. /events/{id}/schedule).
"""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_user
from app.core.security import verify_event_access_token
from app.models import Activity, BLOCK_KINDS, EventBlock, Room, User
from app.schemas.events import (
    BLOCK_KIND_NAMES,
    ActivityRead,
    BlockCreate,
    BlockRead,
    BlockUpdate,
)
from app.services.event_service import (
    can_view_event,
    normalize_dt,
    require_event,
    require_manager,
    utc_naive,
)
from app.services.reg_service import activity_read, room_busy

router = APIRouter(prefix="/events/{event_id}/blocks", tags=["blocks"])

# Стандартный день: 09:00 сбор → 17:00 закрытие (13:00–14:00 обед).
DAY_PRESET = [
    ("Регистрация участников", "registration", "09:00", "10:00"),
    ("Открытие мероприятия", "opening", "10:00", "10:30"),
    ("Утренние сессии", "session", "10:30", "13:00"),
    ("Обед", "lunch", "13:00", "14:00"),
    ("Дневные сессии", "session", "14:00", "17:00"),
    ("Подведение итогов", "closing", "17:00", "18:00"),
]


def _block_read(block: EventBlock) -> BlockRead:
    data = BlockRead.model_validate(block)
    data.kind_name = BLOCK_KIND_NAMES.get(block.kind, block.kind)
    return data


def _validate(body_starts, body_ends, kind: str | None) -> None:
    if body_starts >= body_ends:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Начало блока раньше окончания")
    if kind is not None and kind not in BLOCK_KINDS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Тип блока: {', '.join(BLOCK_KINDS)}",
        )


@router.get("", response_model=list[BlockRead])
def list_blocks(
    event_id: int,
    date: str | None = None,
    user: User | None = Depends(get_optional_user),
    access_token: str | None = Depends(get_event_access_token),
    db: Session = Depends(get_db),
):
    """Блоки плана дня. Участнику доступно, если мероприятие видно."""
    event = require_event(db, event_id)
    if not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")

    q = select(EventBlock).where(EventBlock.event_id == event_id)
    if date:
        try:
            day = dt.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Дата в формате ГГГГ-ММ-ДД")
        q = q.where(EventBlock.starts_at >= normalize_dt(dt.datetime.combine(day, dt.time.min)))
        q = q.where(EventBlock.starts_at <= normalize_dt(dt.datetime.combine(day, dt.time.max)))
    blocks = db.scalars(q.order_by(EventBlock.starts_at, EventBlock.position)).all()
    return [_block_read(b) for b in blocks]


@router.post("", response_model=BlockRead, status_code=status.HTTP_201_CREATED)
def create_block(
    event_id: int,
    body: BlockCreate,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Добавить блок плана дня (например, «Обед» 13:00–14:00)."""
    event = require_event(db, event_id)
    require_manager(db, event, user)

    starts_at, ends_at = utc_naive(body.starts_at), utc_naive(body.ends_at)
    _validate(starts_at, ends_at, body.kind)

    block = EventBlock(
        event_id=event_id,
        title=body.title,
        kind=body.kind,
        description=body.description,
        starts_at=starts_at,
        ends_at=ends_at,
        position=body.position,
    )
    db.add(block)
    db.commit()
    db.refresh(block)
    return _block_read(block)


@router.post("/preset", response_model=list[BlockRead], status_code=status.HTTP_201_CREATED)
def apply_day_preset(
    event_id: int,
    date: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Сгенерировать стандартный день: 09:00 сбор, 13:00 обед, 17:00 закрытие."""
    event = require_event(db, event_id)
    require_manager(db, event, user)
    try:
        day = dt.date.fromisoformat(date)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Дата в формате ГГГГ-ММ-ДД")

    existing = db.scalar(
        select(EventBlock.id).where(
            EventBlock.event_id == event_id,
            EventBlock.starts_at >= normalize_dt(dt.datetime.combine(day, dt.time.min)),
            EventBlock.starts_at <= normalize_dt(dt.datetime.combine(day, dt.time.max)),
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "На этот день план уже есть — удалите блоки или измените их")

    created: list[EventBlock] = []
    for position, (title, kind, start, end) in enumerate(DAY_PRESET):
        block = EventBlock(
            event_id=event_id,
            title=title,
            kind=kind,
            description=None,
            starts_at=normalize_dt(dt.datetime.combine(day, dt.time.fromisoformat(start))),
            ends_at=normalize_dt(dt.datetime.combine(day, dt.time.fromisoformat(end))),
            position=position,
        )
        db.add(block)
        created.append(block)
    db.commit()
    for block in created:
        db.refresh(block)
    return [_block_read(b) for b in created]


@router.patch("/{block_id}", response_model=BlockRead)
def update_block(
    event_id: int,
    block_id: int,
    body: BlockUpdate,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    event = require_event(db, event_id)
    require_manager(db, event, user)
    block = db.get(EventBlock, block_id)
    if block is None or block.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Блок не найден")

    payload = body.model_dump(exclude_unset=True)
    starts_at = utc_naive(payload.get("starts_at", block.starts_at))
    ends_at = utc_naive(payload.get("ends_at", block.ends_at))
    _validate(starts_at, ends_at, payload.get("kind"))

    for field, value in payload.items():
        setattr(block, field, utc_naive(value) if isinstance(value, dt.datetime) else value)
    block.starts_at, block.ends_at = starts_at, ends_at
    db.commit()
    db.refresh(block)
    return _block_read(block)


@router.delete("/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_block(
    event_id: int,
    block_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    event = require_event(db, event_id)
    require_manager(db, event, user)
    block = db.get(EventBlock, block_id)
    if block is None or block.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Блок не найден")
    db.delete(block)
    db.commit()


@router.post("/{block_id}/activity", response_model=ActivityRead, status_code=status.HTTP_201_CREATED)
def block_to_activity(
    event_id: int,
    block_id: int,
    room_id: int | None = None,
    capacity: int | None = None,
    place: str | None = None,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Превратить блок плана в настоящую активность с записью участников.

    Время берётся из блока, поэтому расписание дня не «съезжает».
    """
    event = require_event(db, event_id)
    require_manager(db, event, user)
    block = db.get(EventBlock, block_id)
    if block is None or block.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Блок не найден")
    if block.kind in ("lunch", "break", "registration"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Из перерыва/обеда/регистрации активность не создаётся",
        )

    room: Room | None = None
    if room_id is not None:
        room = db.get(Room, room_id)
        if room is None or room.event_id != event_id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Зал не из этого мероприятия")
        if room_busy(db, room.id, block.starts_at, block.ends_at):
            raise HTTPException(status.HTTP_409_CONFLICT, "Зал занят в это время")

    if not (event.starts_at <= block.starts_at and block.ends_at <= event.ends_at):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Блок вне границ мероприятия")

    from app.services.event_service import scale_limit

    max_capacity = min(
        room.capacity if room is not None else event_capacity_limit(),
        scale_limit(event),
    )
    final_capacity = max_capacity if capacity is None else capacity
    if not (1 <= final_capacity <= max_capacity):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Вместимость 1..{max_capacity} (масштаб мероприятия)",
        )

    act = Activity(
        event_id=event_id,
        room_id=room_id,
        title=block.title,
        description=block.description,
        place=place,
        starts_at=block.starts_at,
        ends_at=block.ends_at,
        capacity=final_capacity,
    )
    db.add(act)
    db.commit()
    db.refresh(act)
    return activity_read(db, act)


def event_capacity_limit() -> int:
    """Потолок вместимости, если зал не выбран (городская площадка)."""
    from app.models import MAX_CAPACITY

    return MAX_CAPACITY