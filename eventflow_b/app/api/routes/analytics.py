"""Аналитика мероприятия для организатора: загрузка залов, популярность активностей."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user
from app.core.async_utils import in_thread
from app.models import Activity, Event, Registration, Room, User
from app.services.event_service import event_registered_users, require_manager, scale_limit
from app.services.reg_service import activity_read_many

router = APIRouter(tags=["analytics"])


@router.get("/events/{event_id}/analytics")
async def event_analytics(event_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Аналитика: считается в отдельном потоке, event loop не блокируется."""
    return await in_thread(_event_analytics, event_id, user, db)


def _event_analytics(event_id: int, user: User, db: Session) -> dict:
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    require_manager(db, event, user)

    activities = db.scalars(
        select(Activity).where(Activity.event_id == event_id).order_by(Activity.starts_at)
    ).all()
    rooms = db.scalars(select(Room).where(Room.event_id == event_id)).all()

    # активность читаем пакетно: комнаты и счётчики — без N+1
    read = activity_read_many(db, activities)
    acts = [
        {
            "activity_id": a["id"],
            "title": a["title"],
            "starts_at": a["starts_at"],
            "ends_at": a["ends_at"],
            "capacity": a["capacity"],
            "registered": a["registered_count"],
            "waitlisted": a["waitlist_count"],
            "available_seats": a["available_seats"],
        }
        for a in read
    ]

    rooms_out = []
    for room in rooms:
        room_acts = [a for a in read if a["room_id"] == room.id]
        total_cap = sum(a["capacity"] for a in room_acts) or 1
        total_reg = sum(a["registered_count"] for a in room_acts)
        rooms_out.append(
            {
                "room_id": room.id,
                "name": room.name,
                "venue_type": room.venue_type,
                "capacity": room.capacity,
                "activities_count": len(room_acts),
                "registered": total_reg,
                "utilization_percent": round(total_reg * 100 / total_cap, 1),
            }
        )

    # Вместимость мероприятия = масштаб события (потолок для уникальных участников),
    # а не сумма capacity по активностям. Иначе 4 активности по 120 дают «480 мест»
    # при реальном лимите 120, и occupancy уходит за 100%.
    limit = scale_limit(event)
    unique_total = event_registered_users(db, event.id)

    # Статистика по дням: уникальные участники в каждый календарный день.
    from collections import defaultdict

    day_reg_rows = db.execute(
        select(
            func.date(Activity.starts_at).label("day"),
            func.count(func.distinct(Registration.user_id)).label("reg"),
        )
        .select_from(Activity)
        .join(Activity.registrations)
        .where(Activity.event_id == event.id)
        .group_by(func.date(Activity.starts_at))
    ).all()
    day_regs = {str(r.day): int(r.reg) for r in day_reg_rows}

    per_day: dict[str, dict] = defaultdict(
        lambda: {"activities": 0, "capacity": 0, "registered": 0, "waitlisted": 0}
    )
    for act, info in zip(activities, acts):
        day = act.starts_at.date().isoformat()
        per_day[day]["activities"] += 1
        per_day[day]["waitlisted"] += info["waitlisted"]
    for d in per_day:
        per_day[d]["capacity"] = limit
        per_day[d]["registered"] = day_regs.get(d, 0)
    days_out = [
        {
            "date": d,
            **per_day[d],
            "available_seats": max(0, per_day[d]["capacity"] - per_day[d]["registered"]),
        }
        for d in sorted(per_day)
    ]

    return {
        "event_id": event_id,
        "title": event.title,
        "total_activities": len(acts),
        "total_capacity": limit,
        "total_registered": unique_total,
        "total_waitlisted": sum(x["waitlisted"] for x in acts),
        "occupancy_percent": round(unique_total * 100 / limit, 1),
        "activities": acts,
        "rooms": rooms_out,
        "activity_dates": [d["date"] for d in days_out],
        "days": days_out,
    }