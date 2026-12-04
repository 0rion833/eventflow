"""Команда мероприятия: менеджеры программы и проверяющие QR."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_admin
from app.models import EVENT_STAFF_NAMES, EventStaff, User
from app.schemas.events import StaffCreate, StaffRead, StaffUpdate
from app.services.event_service import require_event, require_owner

router = APIRouter(prefix="/events/{event_id}/staff", tags=["staff"])


def _staff_read(row: EventStaff, member: User) -> StaffRead:
    return StaffRead(
        user_id=member.id,
        email=member.email,
        username=member.username,
        full_name=member.full_name,
        role=row.role,
        role_name=EVENT_STAFF_NAMES.get(row.role, row.role),
    )


def _row_or_404(db: Session, event_id: int, user_id: int) -> EventStaff:
    row = db.scalar(
        select(EventStaff).where(
            EventStaff.event_id == event_id,
            EventStaff.user_id == user_id,
        )
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Помощник не найден")
    return row


@router.get("", response_model=list[StaffRead])
def list_staff(event_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Состав команды события. Видит только владелец."""
    event = require_event(db, event_id)
    require_owner(event, user)
    rows = db.execute(
        select(EventStaff, User)
        .join(User, User.id == EventStaff.user_id)
        .where(EventStaff.event_id == event_id)
        .order_by(EventStaff.created_at)
    ).all()
    return [_staff_read(row, member) for row, member in rows]


@router.post("", response_model=StaffRead, status_code=status.HTTP_201_CREATED)
def add_staff(
    body: StaffCreate,
    event_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Добавить помощника по e-mail зарегистрированного пользователя."""
    event = require_event(db, event_id)
    require_owner(event, user)

    target = db.scalar(select(User).where(func.lower(User.email) == body.email))
    if target is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Пользователь с таким e-mail не зарегистрирован",
        )
    if target.id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Вы владелец мероприятия")
    if target.role == "guest":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Гость не может быть в команде — нужен аккаунт участника",
        )

    exists = db.scalar(
        select(EventStaff).where(
            EventStaff.event_id == event_id,
            EventStaff.user_id == target.id,
        )
    )
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот пользователь уже в команде мероприятия")

    row = EventStaff(event_id=event_id, user_id=target.id, role=body.role)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # Параллельный запрос уже добавил этого пользователя в команду.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот пользователь уже в команде мероприятия")
    db.refresh(row)
    return _staff_read(row, target)


@router.patch("/{user_id}", response_model=StaffRead)
def update_staff(
    user_id: int,
    body: StaffUpdate,
    event_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Сменить роль помощника: manager ↔ checker."""
    event = require_event(db, event_id)
    require_owner(event, user)
    row = _row_or_404(db, event_id, user_id)
    row.role = body.role
    db.commit()
    db.refresh(row)
    member = db.get(User, user_id)
    return _staff_read(row, member)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_staff(
    user_id: int,
    event_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Убрать помощника из команды события."""
    event = require_event(db, event_id)
    require_owner(event, user)
    row = _row_or_404(db, event_id, user_id)
    db.delete(row)
    db.commit()
