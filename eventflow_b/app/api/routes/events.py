"""Мероприятия: список, создание, расписание по дням, приватные (hex-токен)."""

import datetime as dt
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_admin, require_user
from app.core.async_utils import in_thread
from app.core.security import event_access_token, verify_event_access_token
from app.models import Activity, Comment, Event, EventBlock, EventStaff, Registration, Room, SCALE_LIMITS, User
from app.schemas.events import (
    CopyDayRequest,
    DayInfo,
    EventCreate,
    EventRead,
    EventUpdate,
    IcsImportRequest,
)
from app.services.ics_service import parse_ics
from app.services.reg_service import activity_read_many, room_busy
from app.services.event_service import (
    can_view_event,
    check_scale_allowed,
    event_registered_users,
    event_role,
    need_event,
    require_event,
    require_manager,
    require_owner,
    scale_limit,
    scale_name,
    utc_naive,
    yandex_maps_url,
)

router = APIRouter(prefix="/events", tags=["events"])


def _event_days(db: Session, event: Event) -> list[DayInfo]:
    """Дни мероприятия: один агрегатный запрос вместо трёх на каждый день.

    Вместимость дня = масштаб события (реальный потолок для уникальных
    участников), а не сумма capacity по активностям: один человек занимает
    одно место, даже если записан на несколько активностей дня.
    """
    day_col = func.date(Activity.starts_at)
    rows = db.execute(
        select(
            day_col.label("day"),
            func.count(Activity.id).label("acts"),
        )
        .where(Activity.event_id == event.id)
        .group_by(day_col)
    ).all()
    reg_rows = db.execute(
        select(day_col.label("day"), func.count(func.distinct(Registration.user_id)).label("reg"))
        .select_from(Activity)
        .join(Activity.registrations)
        .where(Activity.event_id == event.id)
        .group_by(day_col)
    ).all()

    stats = {r.day: int(r.acts) for r in rows}
    regs = {r.day: int(r.reg) for r in reg_rows}
    limit = scale_limit(event)

    days: list[DayInfo] = []
    d = event.starts_at.date()
    end = event.ends_at.date()
    while d <= end:
        start = d.isoformat()
        days.append(
            DayInfo(
                date=start,
                activity_count=stats.get(start, 0),
                capacity_total=limit,
                registered_total=regs.get(start, 0),
            )
        )
        d += timedelta(days=1)
    return days


# ── Хелперы видимости и времени — в app/services/event_service.py ─────────────

def _read(
    db: Session,
    event: Event,
    user: User | None = None,
    staff_role: str | None = None,
) -> EventRead:
    data = EventRead.model_validate(event)
    data.days = _event_days(db, event)
    data.days_count = len(data.days)
    data.maps_url = yandex_maps_url(event.address)
    data.scale = getattr(event, "scale", "small")
    data.scale_name = scale_name(event)
    data.capacity_limit = scale_limit(event)
    limit = data.capacity_limit
    registered = event_registered_users(db, event.id)
    data.registered_users = registered
    data.seats_left = max(0, limit - registered)
    data.limit_reached = registered >= limit
    data.comments_count = int(
        db.scalar(select(func.count(Comment.id)).where(Comment.event_id == event.id)) or 0
    )
    if user is not None:
        data.my_role = "owner" if event.organizer_id == user.id else staff_role
    return data


def _read_many(
    db: Session,
    events: list[Event],
    user: User | None = None,
    staff_roles: dict[int, str] | None = None,
) -> list[EventRead]:
    """Список мероприятий без N+1: 5 агрегатных запросов на всю страницу.

    Раньше каждый элемент списка делал 4 запроса (дни, записи, комментарии):
    100 событий = 400+ запросов. Здесь те же данные собираются пакетно —
    один запрос на активности по дням, один на записи по дням, один на
    уникальных участников, один на комментарии.
    """
    if not events:
        return []

    ids = [event.id for event in events]
    day_col = func.date(Activity.starts_at)

    activity_rows = db.execute(
        select(Activity.event_id, day_col.label("day"), func.count(Activity.id).label("acts"))
        .where(Activity.event_id.in_(ids))
        .group_by(Activity.event_id, day_col)
    ).all()
    day_reg_rows = db.execute(
        select(
            Activity.event_id,
            day_col.label("day"),
            func.count(func.distinct(Registration.user_id)).label("reg"),
        )
        .select_from(Activity)
        .join(Activity.registrations)
        .where(Activity.event_id.in_(ids))
        .group_by(Activity.event_id, day_col)
    ).all()
    total_reg_rows = db.execute(
        select(Activity.event_id, func.count(func.distinct(Registration.user_id)).label("reg"))
        .select_from(Activity)
        .join(Activity.registrations)
        .where(Activity.event_id.in_(ids), Registration.status == "active")
        .group_by(Activity.event_id)
    ).all()
    comment_rows = db.execute(
        select(Comment.event_id, func.count(Comment.id).label("n"))
        .where(Comment.event_id.in_(ids))
        .group_by(Comment.event_id)
    ).all()

    activity_stats = {(row.event_id, row.day): int(row.acts) for row in activity_rows}
    day_regs = {(row.event_id, row.day): int(row.reg) for row in day_reg_rows}
    total_regs = {row.event_id: int(row.reg) for row in total_reg_rows}
    comments = {row.event_id: int(row.n) for row in comment_rows}
    roles = staff_roles or {}

    result: list[EventRead] = []
    for event in events:
        data = EventRead.model_validate(event)
        limit = scale_limit(event)
        days: list[DayInfo] = []
        day = event.starts_at.date()
        end = event.ends_at.date()
        while day <= end:
            key = (event.id, day.isoformat())
            days.append(
                DayInfo(
                    date=day.isoformat(),
                    activity_count=activity_stats.get(key, 0),
                    capacity_total=limit,
                    registered_total=day_regs.get(key, 0),
                )
            )
            day += timedelta(days=1)
        data.days = days
        data.days_count = len(days)
        data.maps_url = yandex_maps_url(event.address)
        data.scale = getattr(event, "scale", "small")
        data.scale_name = scale_name(event)
        data.capacity_limit = limit
        registered = total_regs.get(event.id, 0)
        data.registered_users = registered
        data.seats_left = max(0, limit - registered)
        data.limit_reached = registered >= limit
        data.comments_count = comments.get(event.id, 0)
        if user is not None:
            data.my_role = "owner" if event.organizer_id == user.id else roles.get(event.id)
        result.append(data)
    return result


@router.get("", response_model=list[EventRead])
def list_events(
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0,
):
    """Публичная программа: опубликованные мероприятия (гостю/участнику видны).

    Пагинация: limit (1..200, по умолчанию 50) и offset (сдвиг по списку).
    Все агрегаты (дни, записи, комментарии) считаются пакетно — без N+1.
    """
    limit = max(1, min(limit, 200))
    events = db.scalars(
        select(Event)
        .where(Event.is_published.is_(True))
        .order_by(Event.starts_at)
        .limit(limit)
        .offset(offset)
    ).all()
    return _read_many(db, list(events))


@router.get("/mine", response_model=list[EventRead])
def my_events(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
    limit: int = 100,
    offset: int = 0,
):
    """Мероприятия, где пользователь организатор или помощник."""
    limit = max(1, min(limit, 200))
    staff_roles = {
        row.event_id: row.role
        for row in db.scalars(select(EventStaff).where(EventStaff.user_id == user.id)).all()
    }
    events = db.scalars(
        select(Event)
        .where(or_(Event.organizer_id == user.id, Event.id.in_(list(staff_roles))))
        .order_by(Event.starts_at)
        .limit(limit)
        .offset(offset)
    ).all()
    return _read_many(db, list(events), user, staff_roles)


@router.post("", response_model=EventRead, status_code=status.HTTP_201_CREATED)
def create_event(body: EventCreate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if body.starts_at >= body.ends_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Дата начала раньше даты окончания")
    check_scale_allowed(body.scale, user)
    event = Event(
        organizer_id=user.id,
        title=body.title,
        description=body.description,
        address=body.address,
        latitude=body.latitude,
        longitude=body.longitude,
        starts_at=utc_naive(body.starts_at),
        ends_at=utc_naive(body.ends_at),
        is_private=body.is_private,
        is_published=body.is_published,
        scale=body.scale,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return _read(db, event, user)


@router.get("/{event_id}", response_model=EventRead)
def get_event(
    event_id: int,
    user: User | None = Depends(get_optional_user),
    access_token: str | None = Depends(get_event_access_token),
    db: Session = Depends(get_db),
):
    """Мероприятие. Закрытое — только по токену-приглашению (hex, не хранится в БД)."""
    event = need_event(db, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    if not can_view_event(db, event, user, access_token, verify_event_access_token):
        # Не раскрываем существование закрытых мероприятий — 404
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    return _read(db, event, user, event_role(db, event, user) if user is not None else None)


@router.get("/{event_id}/schedule")
async def event_schedule(
    event_id: int,
    date: str | None = None,
    user: User | None = Depends(get_optional_user),
    access_token: str | None = Depends(get_event_access_token),
    db: Session = Depends(get_db),
):
    """Расписание дня: блоки плана дня + активности, с описанием и кнопкой карты.

    `?date=2026-12-01` — только один день; без параметра — вся программа.
    Каждый элемент содержит `maps_url` — ссылку на Яндекс.Карты по адресу.
    """
    return await in_thread(_event_schedule, event_id, date, user, access_token, db)


def _event_schedule(
    event_id: int,
    date: str | None,
    user: User | None,
    access_token: str | None,
    db: Session,
) -> dict:
    event = need_event(db, event_id)
    if event is None or not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")

    day: dt.date | None = None
    if date:
        try:
            day = dt.date.fromisoformat(date)
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Дата в формате ГГГГ-ММ-ДД")

    acts = db.scalars(
        select(Activity).where(Activity.event_id == event_id).order_by(Activity.starts_at)
    ).all()
    blocks = db.scalars(
        select(EventBlock).where(EventBlock.event_id == event_id).order_by(EventBlock.starts_at, EventBlock.position)
    ).all()

    if day is not None:
        acts = [a for a in acts if a.starts_at.date() == day]
        blocks = [b for b in blocks if b.starts_at.date() == day]

    act_infos = {a["id"]: a for a in activity_read_many(db, acts)}
    items: list[dict] = []
    for act in acts:
        item = dict(act_infos.get(act.id, {}))
        item.update(
            {
                "type": "activity",
                "address": event.address,
                "maps_url": yandex_maps_url(event.address)
                or yandex_maps_url(event.address, item.get("place") or item.get("room_name")),
            }
        )
        items.append(item)
    for block in blocks:
        items.append(
            {
                "type": "block",
                "id": block.id,
                "kind": block.kind,
                "title": block.title,
                "description": block.description,
                "starts_at": block.starts_at,
                "ends_at": block.ends_at,
                "position": block.position,
                "address": event.address,
                "maps_url": yandex_maps_url(event.address),
            }
        )
    items.sort(key=lambda x: x["starts_at"])

    dates = sorted({i["starts_at"].date().isoformat() for i in items})
    return {
        "event_id": event.id,
        "title": event.title,
        "address": event.address,
        "maps_url": yandex_maps_url(event.address),
        "date": day.isoformat() if day else None,
        "dates": dates,
        "items": items,
    }


def _oyna(db: Session, event_id: int) -> Event:
    """Найти событие либо поднять 404 (только для организатора)."""
    return require_event(db, event_id)


def _owner_or_403(event: Event, user: User):
    require_owner(event, user)


@router.get("/{event_id}/invite")
def get_invite(event_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Ссылка-приглашение на закрытое мероприятие: ссылка + hex-токен."""
    event = _oyna(db, event_id)
    _owner_or_403(event, user)
    token = event_access_token(event.id)
    return {
        "event_id": event.id,
        "access_token": token,
        "invite_url": f"/#/event/{event.id}?token={token}",
    }


@router.patch("/{event_id}", response_model=EventRead)
def update_event(event_id: int, body: EventUpdate, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    event = _oyna(db, event_id)
    _owner_or_403(event, user)
    payload = body.model_dump(exclude_unset=True)
    if payload.get("scale") is not None:
        check_scale_allowed(payload["scale"], user)
        new_limit = SCALE_LIMITS[payload["scale"]]
        too_big = db.scalar(
            select(Activity.id).where(Activity.event_id == event_id, Activity.capacity > new_limit)
        )
        if too_big is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Нельзя уменьшить масштаб: есть активности больше {new_limit} мест",
            )
    for field, value in payload.items():
        setattr(event, field, value)
    if event.starts_at >= event.ends_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Даты противоречивы")
    event.starts_at = utc_naive(event.starts_at)
    event.ends_at = utc_naive(event.ends_at)
    db.commit()
    db.refresh(event)
    return _read(db, event, user)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    event = _oyna(db, event_id)
    _owner_or_403(event, user)
    db.delete(event)
    db.commit()


# ── Импорт расписания из .ics ───────────────────────────────────────────

@router.post("/{event_id}/import/ics")
def import_ics(
    event_id: int,
    body: IcsImportRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Залить программу из .ics: активности создаются пачкой, без ручного ввода.

    Зал ищем по LOCATION (точное имя или вхождение). Если время выходит за даты
    мероприятия или зал занят — событие пропускаем и объясняем причину.
    """
    event = require_event(db, event_id)
    require_manager(db, event, user)

    items = parse_ics(body.ics)
    if not items:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "В файле нет событий с названием и датой",
        )

    rooms = db.scalars(select(Room).where(Room.event_id == event_id)).all()
    by_name = {room.name.strip().casefold(): room for room in rooms}
    limit = scale_limit(event)
    created: list[Activity] = []
    skipped: list[dict] = []

    for item in items:
        title = item["title"]
        starts_at = utc_naive(item["starts_at"])
        ends_at = utc_naive(item["ends_at"])

        if not (event.starts_at <= starts_at and ends_at <= event.ends_at):
            skipped.append({"title": title, "reason": "вне дат мероприятия"})
            continue

        location = (item.get("location") or "").strip()
        room = by_name.get(location.casefold()) if location else None
        if room is None and location:
            for candidate in rooms:
                if candidate.name.casefold() in location.casefold():
                    room = candidate
                    break

        if room is not None and room_busy(db, room.id, starts_at, ends_at):
            skipped.append({"title": title, "reason": f"зал «{room.name}» занят"})
            continue

        capacity = min(room.capacity, limit) if room is not None else limit
        activity = Activity(
            event_id=event_id,
            room_id=room.id if room is not None else None,
            title=title,
            description=item.get("description"),
            starts_at=starts_at,
            ends_at=ends_at,
            capacity=capacity,
        )
        db.add(activity)
        created.append(activity)

    db.commit()
    for activity in created:
        db.refresh(activity)

    return {
        "created": len(created),
        "skipped": skipped,
        "activities": activity_read_many(db, created),
    }


# ── Копирование дня ──────────────────────────────────────────────────────

@router.post("/{event_id}/schedule/copy")
def copy_schedule_day(
    event_id: int,
    body: CopyDayRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Скопировать блоки и активности одного дня в другой день мероприятия.

    Время сохраняется, дата сдвигается. Если зал на новом дне занят или
    событие выходит за границы мероприятия — строка пропускается с причиной.
    """
    event = require_event(db, event_id)
    require_manager(db, event, user)

    if body.from_date == body.to_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Выберите другой день")
    if not (event.starts_at.date() <= body.to_date <= event.ends_at.date()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Целевой день вне дат мероприятия",
        )

    day_start = utc_naive(dt.datetime.combine(body.from_date, dt.time.min))
    day_end = utc_naive(dt.datetime.combine(body.from_date, dt.time.max))
    shift = dt.timedelta(days=(body.to_date - body.from_date).days)

    blocks = db.scalars(
        select(EventBlock).where(
            EventBlock.event_id == event_id,
            EventBlock.starts_at >= day_start,
            EventBlock.starts_at <= day_end,
        )
    ).all()
    acts = db.scalars(
        select(Activity).where(
            Activity.event_id == event_id,
            Activity.starts_at >= day_start,
            Activity.starts_at <= day_end,
        )
    ).all()

    blocks_created = 0
    activities_created = 0
    skipped: list[dict] = []

    if body.copy_blocks:
        for block in blocks:
            starts_at = block.starts_at + shift
            ends_at = block.ends_at + shift
            if not (event.starts_at <= starts_at and ends_at <= event.ends_at):
                skipped.append({"title": block.title, "reason": "вне границ мероприятия"})
                continue
            db.add(
                EventBlock(
                    event_id=event_id,
                    title=block.title,
                    kind=block.kind,
                    description=block.description,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    position=block.position,
                )
            )
            blocks_created += 1

    if body.copy_activities:
        for act in acts:
            starts_at = act.starts_at + shift
            ends_at = act.ends_at + shift
            if not (event.starts_at <= starts_at and ends_at <= event.ends_at):
                skipped.append({"title": act.title, "reason": "вне границ мероприятия"})
                continue
            if act.room_id is not None and room_busy(db, act.room_id, starts_at, ends_at):
                skipped.append({"title": act.title, "reason": "зал занят"})
                continue
            db.add(
                Activity(
                    event_id=event_id,
                    room_id=act.room_id,
                    title=act.title,
                    description=act.description,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    capacity=act.capacity,
                )
            )
            activities_created += 1

    db.commit()
    return {
        "blocks_created": blocks_created,
        "activities_created": activities_created,
        "skipped": skipped,
    }


# ── CSV для организатора: расписание мероприятия ────────────────────────

@router.get("/{event_id}/schedule.csv")
async def schedule_csv(event_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """CSV расписания: блоки плана дня + активности, с залами и загрузкой.

    Организатор скачивает таблицу и проверяет план прямо в Excel.
    """
    return await in_thread(_schedule_csv, event_id, user, db)


def _schedule_csv(event_id: int, user: User, db: Session):
    import csv
    import io

    from fastapi.responses import Response

    from app.models import EventBlock, Room
    from app.services.reg_service import waitlist_count

    event = require_event(db, event_id)
    require_manager(db, event, user)

    acts = db.scalars(select(Activity).where(Activity.event_id == event_id).order_by(Activity.starts_at)).all()
    blocks = db.scalars(
        select(EventBlock).where(EventBlock.event_id == event_id).order_by(EventBlock.starts_at)
    ).all()
    rooms = {r.id: r.name for r in db.scalars(select(Room).where(Room.event_id == event_id)).all()}

    # Одна пара запросов на все активности вместо N+1 (reg + waitlist на каждую).
    from app.services.reg_service import counts_by_activity

    counts = counts_by_activity(db, [a.id for a in acts])

    rows: list[dict] = []
    for act in acts:
        c = counts.get(act.id, {"registered": 0, "waitlisted": 0})
        rows.append(
            {
                "start": act.starts_at,
                "end": act.ends_at,
                "type": "Активность",
                "title": act.title,
                "room": rooms.get(act.room_id, "") if act.room_id else "",
                "capacity": act.capacity,
                "registered": c["registered"],
                "waitlist": c["waitlisted"],
            }
        )
    for block in blocks:
        rows.append(
            {
                "start": block.starts_at,
                "end": block.ends_at,
                "type": f"Блок: {block.kind}",
                "title": block.title,
                "room": "",
                "capacity": "",
                "registered": "",
                "waitlist": "",
            }
        )
    rows.sort(key=lambda r: r["start"])

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Дата", "Начало", "Конец", "Тип", "Название", "Зал", "Вместимость", "Записано", "Лист ожидания"])
    for r in rows:
        w.writerow([
            r["start"].strftime("%d.%m.%Y"),
            r["start"].strftime("%H:%M"),
            r["end"].strftime("%H:%M"),
            r["type"],
            r["title"],
            r["room"],
            r["capacity"],
            r["registered"],
            r["waitlist"],
        ])
    data = "\ufeff" + buf.getvalue().replace("\r\n", "\n")
    return Response(
        data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="event-{event_id}-schedule.csv"'},
    )
