"""Бизнес-правила: пересечения расписания, лимиты вместимости, лист ожидания.

Всё проверяется на сервере (клиенту не доверяем), одной функцией из разных мест.
"""

from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import Activity, Registration, Room, WaitlistEntry


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    """Полуоткрытые интервалы [start, end): активность B перекрывает A, если a_start < b_end и b_start < a_end."""
    return a_start < b_end and b_start < a_end


def room_busy(db: Session, room_id: int, starts_at: datetime, ends_at: datetime, exclude_activity_id: int | None = None) -> bool:
    """Занят ли зал в интервале (другое активностью, кроме exclude_activity_id)."""
    q = select(Activity).where(Activity.room_id == room_id)
    if exclude_activity_id is not None:
        q = q.where(Activity.id != exclude_activity_id)
    for act in db.scalars(q):  # активностей мало — линейная проверка проста и понятна
        if overlaps(act.starts_at, act.ends_at, starts_at, ends_at):
            return True
    return False


def user_conflict(db: Session, user_id: int, starts_at: datetime, ends_at: datetime) -> Activity | None:
    """Есть ли у пользователя запись на активность в this интервале."""
    return db.scalar(
        select(Activity)
        .join(Registration, Registration.activity_id == Activity.id)
        .where(
            Registration.user_id == user_id,
            Registration.status == "active",
            Activity.starts_at < ends_at,
            Activity.ends_at > starts_at,
        )
    )


def active_registered_count(db: Session, activity_id: int) -> int:
    return int(db.scalar(
        select(func.count()).select_from(Registration)
        .where(Registration.activity_id == activity_id, Registration.status == "active")
    ) or 0)


def waitlist_count(db: Session, activity_id: int) -> int:
    return int(db.scalar(
        select(func.count()).select_from(WaitlistEntry)
        .where(WaitlistEntry.activity_id == activity_id)
    ) or 0)


def activity_read(db: Session, act: Activity) -> dict:
    room_name = None
    room_floor = None
    if act.room_id:
        row = db.execute(select(Room.name, Room.floor).where(Room.id == act.room_id)).first()
        if row is not None:
            room_name, room_floor = row
    reg = active_registered_count(db, act.id)
    return {
        "id": act.id,
        "event_id": act.event_id,
        "room_id": act.room_id,
        "room_name": room_name,
        "room_floor": room_floor,
        "title": act.title,
        "description": act.description,
        "place": act.place,
        "starts_at": act.starts_at,
        "ends_at": act.ends_at,
        "capacity": act.capacity,
        "registered_count": reg,
        "available_seats": max(0, act.capacity - reg),
        "waitlist_count": waitlist_count(db, act.id),
    }


def counts_by_activity(db: Session, activity_ids: list[int]) -> dict[int, dict[str, int]]:
    """Одна пара запросов вместо N+1: {activity_id: {'registered': n, 'waitlisted': m}}.

    Используется в аналитике и CSV, где активностей десятки.
    """
    if not activity_ids:
        return {}
    reg_rows = db.execute(
        select(Registration.activity_id, func.count())
        .where(Registration.activity_id.in_(activity_ids), Registration.status == "active")
        .group_by(Registration.activity_id)
    ).all()
    wait_rows = db.execute(
        select(WaitlistEntry.activity_id, func.count())
        .where(WaitlistEntry.activity_id.in_(activity_ids))
        .group_by(WaitlistEntry.activity_id)
    ).all()
    out = {aid: {"registered": 0, "waitlisted": 0} for aid in activity_ids}
    for aid, cnt in reg_rows:
        out.setdefault(aid, {"registered": 0, "waitlisted": 0})["registered"] = int(cnt)
    for aid, cnt in wait_rows:
        out.setdefault(aid, {"registered": 0, "waitlisted": 0})["waitlisted"] = int(cnt)
    return out


def activity_read_many(db: Session, acts: list[Activity]) -> list[dict]:
    """Списки активностей без N+1: комнаты и счётчики — двумя запросами."""
    if not acts:
        return []
    room_ids = {a.room_id for a in acts if a.room_id}
    rooms = {}
    if room_ids:
        rooms = {
            rid: (name, floor)
            for rid, name, floor in db.execute(
                select(Room.id, Room.name, Room.floor).where(Room.id.in_(room_ids))
            ).all()
        }
    counts = counts_by_activity(db, [a.id for a in acts])
    out = []
    for act in acts:
        c = counts.get(act.id, {"registered": 0, "waitlisted": 0})
        reg = c["registered"]
        room_info = rooms.get(act.room_id) if act.room_id else None
        out.append(
            {
                "id": act.id,
                "event_id": act.event_id,
                "room_id": act.room_id,
                "room_name": room_info[0] if room_info else None,
                "room_floor": room_info[1] if room_info else None,
                "title": act.title,
                "description": act.description,
                "place": act.place,
                "starts_at": act.starts_at,
                "ends_at": act.ends_at,
                "capacity": act.capacity,
                "registered_count": reg,
                "available_seats": max(0, act.capacity - reg),
                "waitlist_count": c["waitlisted"],
            }
        )
    return out


def remaining_seats(db: Session, act: Activity) -> int:
    return act.capacity - active_registered_count(db, act.id)


def utc_now() -> datetime:
    """Текущее время для отметок присутствия (в формате текущей БД)."""
    from datetime import timezone

    from app.services.event_service import normalize_dt

    return normalize_dt(datetime.now(timezone.utc))


def waitlist_positions(db: Session, activity_id: int) -> dict[int, int]:
    """Позиции в очереди: {entry_id: position} (FIFO по created_at)."""
    entries = db.scalars(
        select(WaitlistEntry)
        .where(WaitlistEntry.activity_id == activity_id)
        .order_by(WaitlistEntry.created_at)
    ).all()
    return {e.id: i for i, e in enumerate(entries, start=1)}


def promote_from_waitlist(db: Session, activity_id: int) -> None:
    """После освобождения места записать первого подходящего из очереди (без пересечений).

    У пользователя могла остаться отменённая запись на эту активность — тогда
    её нужно оживить: в таблице UNIQUE(activity_id, user_id), и вставка новой
    строки упала бы с IntegrityError (500 вместо промоушена).
    """
    act = db.get(Activity, activity_id)
    if act is None:
        return
    entries = db.scalars(
        select(WaitlistEntry)
        .where(WaitlistEntry.activity_id == activity_id)
        .order_by(WaitlistEntry.created_at)
    ).all()
    for entry in entries:
        if remaining_seats(db, act) <= 0:
            return
        if user_conflict(db, entry.user_id, act.starts_at, act.ends_at) is not None:
            continue

        existing = db.scalar(
            select(Registration).where(
                Registration.activity_id == activity_id,
                Registration.user_id == entry.user_id,
            )
        )
        if existing is not None:
            if existing.status == "active":
                # Уже записан (например, успел записаться сам) — просто убираем из очереди.
                db.delete(entry)
                db.commit()
                return
            existing.status = "active"
            existing.checked_in_at = None
        else:
            db.add(Registration(activity_id=activity_id, user_id=entry.user_id, status="active"))
        db.delete(entry)
        db.commit()
        return