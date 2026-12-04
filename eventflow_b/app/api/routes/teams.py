"""Команды участников мероприятия: создание, вступление по коду, выход."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_user
from app.models import Activity, Event, Registration, Team, TeamMember, User
from app.schemas.events import TeamCreate, TeamJoin, TeamMemberRead, TeamRead
from app.services.event_service import event_role, require_event

router = APIRouter(prefix="/events/{event_id}/teams", tags=["teams"])

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _require_enabled(event: Event) -> None:
    if not event.teams_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Команды на этом мероприятии не включены")


def _is_participant(db: Session, event_id: int, user_id: int) -> bool:
    return (
        db.scalar(
            select(Registration.id)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(
                Activity.event_id == event_id,
                Registration.user_id == user_id,
                Registration.status == "active",
            )
            .limit(1)
        )
        is not None
    )


def _ensure_view_access(db: Session, event: Event, user: User) -> str | None:
    """Команды видят участники события и его команда."""
    role = event_role(db, event, user)
    if role is not None:
        return role
    if _is_participant(db, event.id, user.id):
        return None
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Команды доступны участникам мероприятия")


def _require_participant(db: Session, event: Event, user: User) -> None:
    if event_role(db, event, user) is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Команда мероприятия не участвует в командах участников",
        )
    if not _is_participant(db, event.id, user.id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Сначала запишитесь на любую активность мероприятия",
        )


def _new_code(db: Session) -> str:
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if db.scalar(select(Team.id).where(Team.join_code == code)) is None:
            return code
    raise HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Не удалось подобрать код команды, попробуйте ещё раз",
    )


def _members(db: Session, team_id: int) -> list[tuple[TeamMember, User]]:
    return db.execute(
        select(TeamMember, User)
        .join(User, User.id == TeamMember.user_id)
        .where(TeamMember.team_id == team_id)
        .order_by(TeamMember.created_at)
    ).all()


def _read(db: Session, team: Team, user: User, staff: bool) -> TeamRead:
    rows = _members(db, team.id)
    mine = next((row for row, _ in rows if row.user_id == user.id), None)
    return TeamRead(
        id=team.id,
        event_id=team.event_id,
        name=team.name,
        captain_id=team.captain_id,
        join_code=team.join_code if (staff or mine is not None) else None,
        member_count=len(rows),
        members=[
            TeamMemberRead(
                user_id=member.id,
                username=member.username,
                full_name=member.full_name,
                role=row.role,
            )
            for row, member in rows
        ],
        is_mine=mine is not None,
        my_role=mine.role if mine is not None else None,
    )


@router.get("", response_model=list[TeamRead])
def list_teams(event_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Команды мероприятия: участникам и команде события."""
    event = require_event(db, event_id)
    _require_enabled(event)
    staff_role = _ensure_view_access(db, event, user)
    teams = db.scalars(
        select(Team).where(Team.event_id == event_id).order_by(Team.created_at)
    ).all()
    return [_read(db, team, user, staff_role is not None) for team in teams]


@router.post("", response_model=TeamRead, status_code=status.HTTP_201_CREATED)
def create_team(
    body: TeamCreate,
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Создать команду: создатель становится капитаном."""
    event = require_event(db, event_id)
    _require_enabled(event)
    _require_participant(db, event, user)

    already = db.scalar(
        select(TeamMember).where(
            TeamMember.event_id == event_id,
            TeamMember.user_id == user.id,
        )
    )
    if already is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже в команде этого мероприятия")

    team = Team(
        event_id=event_id,
        name=body.name.strip(),
        join_code=_new_code(db),
        captain_id=user.id,
    )
    db.add(team)
    try:
        db.flush()
        db.add(TeamMember(team_id=team.id, event_id=event_id, user_id=user.id, role="captain"))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Команда с таким названием уже есть")
    db.refresh(team)
    return _read(db, team, user, False)


@router.post("/join", response_model=TeamRead)
def join_team(
    body: TeamJoin,
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Вступить в команду по коду."""
    event = require_event(db, event_id)
    _require_enabled(event)
    _require_participant(db, event, user)

    team = db.scalar(
        select(Team).where(Team.event_id == event_id, Team.join_code == body.code)
    )
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Команда с таким кодом не найдена")

    already = db.scalar(
        select(TeamMember).where(
            TeamMember.event_id == event_id,
            TeamMember.user_id == user.id,
        )
    )
    if already is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже в команде этого мероприятия")

    db.add(TeamMember(team_id=team.id, event_id=event_id, user_id=user.id, role="member"))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже в команде этого мероприятия")
    return _read(db, team, user, False)


@router.delete("/{team_id}/membership", status_code=status.HTTP_204_NO_CONTENT)
def leave_team(
    team_id: int,
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Выйти из команды. Капитан передаёт роль или удаляет пустую команду."""
    require_event(db, event_id)
    team = db.scalar(select(Team).where(Team.id == team_id, Team.event_id == event_id))
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Команда не найдена")

    row = db.scalar(
        select(TeamMember).where(
            TeamMember.team_id == team_id,
            TeamMember.user_id == user.id,
        )
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вы не в этой команде")

    others = db.execute(
        select(TeamMember)
        .where(TeamMember.team_id == team_id, TeamMember.user_id != user.id)
        .order_by(TeamMember.created_at)
    ).scalars().all()
    if row.role == "captain":
        if not others:
            db.delete(team)
            db.commit()
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        new_captain = others[0]
        new_captain.role = "captain"
        team.captain_id = new_captain.user_id
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(
    team_id: int,
    event_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Удалить команду: капитан или команда события."""
    event = require_event(db, event_id)
    team = db.scalar(select(Team).where(Team.id == team_id, Team.event_id == event_id))
    if team is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Команда не найдена")

    role = event_role(db, event, user)
    is_captain = team.captain_id == user.id
    if role not in ("owner", "manager") and not is_captain:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Удалить команду может капитан или организатор")

    db.delete(team)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
