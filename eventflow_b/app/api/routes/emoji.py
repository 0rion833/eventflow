"""Эмодзи: каталог для пикера, анимированные картинки, zip-пак и реакции.

Пикер на фронте: GET /api/v1/emoji → список [char, code, svg_url].
Кнопка рядом с полем ввода берёт отсюда же — сервер ничего не навязывает.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_event_access_token, get_optional_user, require_user
from app.core.security import verify_event_access_token
from app.models import Activity, Event, REACTION_EMOJI, Reaction, User
from app.services import emoji_service
from app.services.event_service import can_view_event

router = APIRouter(tags=["emoji"])

# Реакции — только четыре «лёгких» эмодзи. Каталог остаётся большим для
# комментариев, но сервер не принимает в реакции что попало.
_REACTION_SET = {char.replace("\ufe0f", "") for char in REACTION_EMOJI}


def _reaction_char(item: dict) -> str | None:
    char = item["char"]
    if char.replace("\ufe0f", "") in _REACTION_SET:
        # Храним канонический вариант из REACTION_EMOJI (например, ❤️ с VS16).
        for allowed in REACTION_EMOJI:
            if allowed.replace("\ufe0f", "") == char.replace("\ufe0f", ""):
                return allowed
    return None


@router.get("/emoji")
def emoji_catalog():
    """Каталог эмодзи для кнопки-пикера (из официального gemoji).

    Каждый элемент — сам символ (`char`, например 🔥), код `:fire:`, имя,
    категория и ссылка на анимированный SVG. Избранные (featured) идут первыми.
    """
    return {
        "count": len(emoji_service.EMOJI),
        "emoji": emoji_service.catalog(),
        "pack_url": "/api/v1/emoji/pack.zip",
        "static_base": "/static/emoji",
        "vendor": "github/gemoji",
    }


@router.get("/emoji/pack.zip", include_in_schema=False)
def emoji_pack():
    """Скачать весь набор анимированных эмодзи (SVG + catalog.json)."""
    return Response(
        emoji_service.pack_zip(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="eventflow-emoji-animated.zip"'},
    )


@router.get("/emoji/map", include_in_schema=False)
def emoji_map():
    """Карта «символ → анимированный URL»: фронт заменяет в тексте любой
    юникод-эмодзи (😍, 🔥, ✅ …) на анимацию из /static/vendor/fluent."""
    return {"map": emoji_service.animated_map()}


@router.get("/emoji/{code}.svg", include_in_schema=False)
def emoji_svg(code: str, size: int = 64):
    """Анимированная SVG-картинка эмодзи (файл кэшируется в static/emoji/inline/).

    Неизвестный код — 404, а не 500: раньше animated_svg бросал ValueError.
    Если папка кэша недоступна для записи (read-only диск), отдаём SVG из
    памяти — картинка важнее кэша.
    """
    size = max(24, min(size, 256))
    try:
        path = emoji_service.svg_file(code, size=size)
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Такого эмодзи нет в каталоге")
    except OSError:
        return Response(emoji_service.animated_svg(code, size=size), media_type="image/svg+xml")
    return FileResponse(path, media_type="image/svg+xml")


# ── Реакции на активность (эмодзи выбирается из каталога) ────────────────

def _activity_or_404(db: Session, activity_id: int) -> Activity:
    act = db.get(Activity, activity_id)
    if act is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")
    return act


def _visible_activity_or_404(
    db: Session, activity_id: int, user: User | None, access_token: str | None
) -> Activity:
    """Активность события, которое пользователь может видеть.

    Закрытое (неопубликованное) мероприятие доступно команде или по токену-
    приглашению. Без этого любой авторизованный мог бы смотреть и ставить
    реакции на активности невидимого события и узнавать об их существовании.
    """
    act = _activity_or_404(db, activity_id)
    event = db.get(Event, act.event_id)
    if event is None or not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")
    return act


def _summary(db: Session, activity_id: int, user: User | None) -> list[dict]:
    rows = db.execute(
        select(Reaction.emoji, Reaction.user_id).where(Reaction.activity_id == activity_id)
    ).all()
    mine = {r.emoji for r in rows if user is not None and r.user_id == user.id}
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.emoji] = counts.get(r.emoji, 0) + 1
    out = []
    for char, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        item = emoji_service.BY_CHAR.get(char)
        out.append(
            {
                "emoji": char,
                "code": item["code"] if item else None,
                "name": item["name"] if item else None,
                "count": count,
                "mine": char in mine,
                "animated_url": emoji_service.animated_url(item["code"]) if item else None,
                "svg_url": f"/api/v1/emoji/{item['code']}.svg" if item else None,
                "static_url": emoji_service.static_url(item["code"]) if item else None,
            }
        )
    return out


@router.get("/activities/{activity_id}/reactions")
def list_reactions(
    activity_id: int,
    access_token: str | None = Depends(get_event_access_token),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Сводка реакций: сколько каких эмодзи и какие поставил текущий пользователь."""
    _visible_activity_or_404(db, activity_id, user, access_token)
    return {"activity_id": activity_id, "reactions": _summary(db, activity_id, user)}


@router.post("/activities/{activity_id}/reactions", status_code=status.HTTP_201_CREATED)
def add_reaction(
    activity_id: int,
    emoji: str,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Поставить эмодзи-реакцию. Принимает `:fire:`, `fire` или сам символ 🔥."""
    _visible_activity_or_404(db, activity_id, user, access_token)
    item = emoji_service.resolve(emoji)
    if item is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такого эмодзи нет в каталоге")
    char = _reaction_char(item)
    if char is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Для реакций доступны только: {' '.join(REACTION_EMOJI)}",
        )

    exists = db.scalar(select(Reaction).where(
        Reaction.activity_id == activity_id,
        Reaction.user_id == user.id,
        Reaction.emoji == char,
    ))
    if exists is None:
        db.add(Reaction(activity_id=activity_id, user_id=user.id, emoji=char))
        try:
            db.commit()
        except IntegrityError:
            # Двойной клик/параллельный запрос: реакция уже стоит, это не ошибка.
            db.rollback()
    return {"activity_id": activity_id, "reactions": _summary(db, activity_id, user)}


@router.delete("/activities/{activity_id}/reactions", status_code=status.HTTP_204_NO_CONTENT)
def remove_reaction(
    activity_id: int,
    emoji: str,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Убрать свою реакцию (повторное нажатие на эмодзи)."""
    _visible_activity_or_404(db, activity_id, user, access_token)
    item = emoji_service.resolve(emoji)
    if item is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Такого эмодзи нет в каталоге")
    char = _reaction_char(item)
    if char is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Для реакций доступны только: {' '.join(REACTION_EMOJI)}",
        )
    row = db.scalar(select(Reaction).where(
        Reaction.activity_id == activity_id,
        Reaction.user_id == user.id,
        Reaction.emoji == char,
    ))
    if row is not None:
        db.delete(row)
        db.commit()