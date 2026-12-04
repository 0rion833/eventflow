"""Комментарии под мероприятием.

Правила:
- читать может тот, кому видно мероприятие (закрытое — по токену);
- писать — только авторизованный участник/организатор;
- удалять — автор или владелец мероприятия;
- текст ограничен 2000 символами (клиент ещё и заменяет слова на эмодзи).
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_user
from app.core.security import verify_event_access_token
from app.models import Comment, Event, User
from app.schemas.events import CommentCreate, CommentRead
from app.services.event_service import can_view_event, need_event

router = APIRouter(prefix="/events/{event_id}/comments", tags=["comments"])


def _visible_event(db: Session, event_id: int, user: User | None, access_token: str | None) -> Event:
    event = need_event(db, event_id)
    if event is None or not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    return event


def _read(comment: Comment, viewer: User | None, event: Event) -> CommentRead:
    data = CommentRead.model_validate(comment)
    data.can_delete = bool(
        viewer is not None and (viewer.id == comment.user_id or viewer.id == event.organizer_id)
    )
    return data


@router.get("")
def list_comments(
    event_id: int,
    access_token: str | None = Depends(get_event_access_token),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
    limit: int = 100,
    offset: int = 0,
):
    """Комментарии мероприятия (старые сверху, как в ленте)."""
    event = _visible_event(db, event_id, user, access_token)
    limit = max(1, min(limit, 200))
    offset = max(0, offset)

    total = int(
        db.scalar(select(func.count(Comment.id)).where(Comment.event_id == event_id)) or 0
    )
    rows = db.scalars(
        select(Comment)
        .where(Comment.event_id == event_id)
        .order_by(Comment.created_at, Comment.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "event_id": event_id,
        "total": total,
        "comments": [_read(c, user, event) for c in rows],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_comment(
    event_id: int,
    body: CommentCreate,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Оставить комментарий под мероприятием."""
    event = _visible_event(db, event_id, user, access_token)
    text = body.text.strip()
    if not text:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Комментарий пустой")

    comment = Comment(event_id=event_id, user_id=user.id, text=text)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return _read(comment, user, event)


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_comment(
    event_id: int,
    comment_id: int,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Удалить свой комментарий (или любой — организатору мероприятия)."""
    event = _visible_event(db, event_id, user, access_token)
    comment = db.get(Comment, comment_id)
    if comment is None or comment.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Комментарий не найден")
    if comment.user_id != user.id and event.organizer_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Можно удалять только свои комментарии")
    db.delete(comment)
    db.commit()
