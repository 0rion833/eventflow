"""Пользователь: личное расписание и публичный профиль по спец-ID."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import Activity, Event, Registration, Room, User
from app.schemas.auth import UserProfilePublic
from app.services.profile_service import find_by_public_code
from app.services.reg_service import activity_read_many

router = APIRouter(tags=["users"])


@router.get("/users/me/schedule")
def my_schedule(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Активные записи участника: время, зал, название, статус, код для QR."""
    rows = db.execute(
        select(Registration, Activity, Event, Room)
        .join(Activity, Activity.id == Registration.activity_id)
        .join(Event, Event.id == Activity.event_id)
        .outerjoin(Room, Room.id == Activity.room_id)
        .where(Registration.user_id == user.id, Registration.status == "active")
        .order_by(Activity.starts_at)
    ).all()

    acts = [act for _, act, _, _ in rows]
    act_map = {a["id"]: a for a in activity_read_many(db, acts)}

    out = []
    for reg, act, ev, room in rows:
        info = act_map.get(act.id, {})
        out.append(
            {
                "registration_id": reg.id,
                "activity": info,
                "event_title": ev.title,
                "event_id": ev.id,
                "room_name": act.place or (room.name if room else None),
                "checked_in": reg.checked_in_at is not None,
                "status": reg.status,
            }
        )
    return out


@router.get("/users/{public_code}", response_model=UserProfilePublic)
def public_profile(public_code: str, db: Session = Depends(get_db)):
    """Публичный профиль по спец-ID (EF-7K3M9Q): без почты и внутреннего id.

    По этому адресу открывается карточка автора комментария или организатора.
    """
    user = find_by_public_code(db, public_code)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Профиль не найден")

    events_count = int(
        db.scalar(
            select(func.count(Event.id)).where(
                Event.organizer_id == user.id,
                Event.is_published.is_(True),
            )
        )
        or 0
    )
    data = UserProfilePublic.model_validate(user)
    data.events_count = events_count
    return data