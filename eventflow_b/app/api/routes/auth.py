"""Auth: регистрация участника и организатора, вход, профиль.

Бизнес-логика — в app/services/auth_service.py; здесь только HTTP-слой.
"""

import base64
import binascii
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user, get_db
from app.core.config import BASE_DIR, settings
from app.core.ratelimit import rate_limit
from app.schemas.auth import (
    AvatarUpload,
    LoginRequest,
    ProfileUpdate,
    RegisterOrganizer,
    RegisterParticipant,
    TokenResponse,
    UserRead,
)
from app.services.auth_service import AuthError, authenticate, issue_token, register_organizer, register_participant
from app.services.links import short_link
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

# Перебор паролей и массовая регистрация — самые дешёвые атаки, поэтому
# вход и регистрация ограничены по IP (лимиты настраиваются в .env).
_login_limit = Depends(rate_limit("auth:login", settings.rate_limit_login_per_minute))
_register_limit = Depends(rate_limit("auth:register", settings.rate_limit_register_per_minute))


@router.post(
    "/register/participant",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_register_limit],
)
def create_participant(body: RegisterParticipant, db=Depends(get_db)):
    """Участник: логин, почта, имя, пароль. Роль — user (может записываться)."""
    try:
        user = register_participant(db, body)
    except AuthError as e:
        raise HTTPException(e.code, e.message)
    return issue_token(user, db)


@router.post(
    "/register/organizer",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[_register_limit],
)
def create_organizer(body: RegisterOrganizer, db=Depends(get_db)):
    """Организатор: название организации, почта, пароль (+ invite-код). Роль — admin."""
    # Регистрация организатора открыта по умолчанию: код не обязателен.
    # Если код прислали — он должен совпадать; при ORGANIZER_INVITE_REQUIRED=True
    # код обязателен (старое поведение).
    code = (body.invite_code or "").strip()
    invite_ok = code == settings.organizer_invite_code if code else not settings.organizer_invite_required
    try:
        user = register_organizer(db, body, invite_ok)
    except AuthError as e:
        raise HTTPException(e.code, e.message)
    return issue_token(user, db)


@router.post("/login", response_model=TokenResponse, dependencies=[_login_limit])
def login(body: LoginRequest, db=Depends(get_db)):
    """Вход по почте и паролю."""
    try:
        user = authenticate(db, body)
    except AuthError as e:
        raise HTTPException(e.code, e.message)
    return issue_token(user, db)


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user), db=Depends(get_db)):
    """Профиль. Если у старого пользователя нет спец-ID — создаём на месте."""
    from app.services.profile_service import ensure_public_code

    body = UserRead.model_validate(user)
    body.public_code = ensure_public_code(db, user)
    return body


def _clean_url(value: str | None, *, allow_data: bool = False) -> str | None:
    """Пропускаем только http(s), наши загруженные аватары /static/uploads/avatars/
    и (для аватара) data:image — без javascript: и прочих схем."""
    text = (value or "").strip()
    if not text:
        return None
    low = text.lower()
    if low.startswith(("http://", "https://")):
        return text[:800]
    if low.startswith("/static/uploads/avatars/"):
        return text[:800]
    if allow_data and low.startswith("data:image/") and "base64," in low:
        return text[:800] if len(text) <= 800 else None
    return None


@router.patch("/me", response_model=UserRead)
def update_me(
    body: ProfileUpdate,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Настройки профиля: имя, описание, аватар и соцсети."""
    payload = body.model_dump(exclude_unset=True)

    if "avatar_url" in payload:
        user.avatar_url = _clean_url(payload["avatar_url"], allow_data=True)
    if "website" in payload:
        user.website = _clean_url(payload["website"])
    if "vk" in payload:
        user.vk = _clean_url(payload["vk"])
    if "github" in payload:
        raw = (payload["github"] or "").strip().lstrip("@")
        user.github = _clean_url(raw) or (f"https://github.com/{raw}"[:255] if raw else None)
    if "telegram" in payload:
        user.telegram = (payload["telegram"] or "").strip().lstrip("@")[:120] or None

    for field in ("full_name", "org_name", "bio"):
        if field in payload:
            value = (payload[field] or "").strip()
            setattr(user, field, value or None)

    db.commit()
    db.refresh(user)
    return UserRead.model_validate(user)


_AVATAR_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,(.+)$", re.IGNORECASE | re.DOTALL)
_AVATAR_MAX_BYTES = 400_000


@router.post("/me/avatar", response_model=UserRead)
def upload_avatar(
    body: AvatarUpload,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """Загрузить аватар файлом: сохраняем в static/uploads/avatars и отдаём URL.

    Браузер заранее уменьшает картинку до 256×256, поэтому тело запроса
    остаётся небольшим. Тип проверяем по сигнатуре файла, а не по расширению.
    """
    match = _AVATAR_RE.match(body.data.strip())
    if match is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Нужна картинка PNG, JPEG или WebP",
        )

    ext = match.group(1).lower()
    if ext == "jpeg":
        ext = "jpg"
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Повреждённые данные картинки")

    if len(raw) > _AVATAR_MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Аватар больше 400 КБ")
    if not (
        raw.startswith(b"\x89PNG\r\n\x1a\n")
        or raw.startswith(b"\xff\xd8\xff")
        or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    ):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Файл не похож на картинку")

    folder = BASE_DIR / "static" / "uploads" / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{user.id}-{uuid.uuid4().hex[:12]}.{ext}"
    (folder / name).write_bytes(raw)

    user.avatar_url = f"/static/uploads/avatars/{name}"
    db.commit()
    db.refresh(user)
    return UserRead.model_validate(user)


@router.get("/me/qr", include_in_schema=False)
def my_profile_qr(request: Request, user: User = Depends(get_current_user), db=Depends(get_db)):
    """QR визитки профиля: ссылка на быструю проверку «ЕСТЬ / НЕТ»."""
    from app.services.profile_service import ensure_public_code

    code = ensure_public_code(db, user)
    return {
        "public_code": code,
        "payload": short_link(request, code.split("-", 1)[-1]),
        "png_url": "/api/v1/auth/me/qr.png",
        "svg_url": "/api/v1/auth/me/qr.svg",
    }


@router.get("/me/qr.png", include_in_schema=False)
def my_profile_qr_png(
    request: Request,
    scale: int = 8,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    from fastapi.responses import Response

    from app.services.profile_service import ensure_public_code
    from app.services.qr_service import qr_png

    code = ensure_public_code(db, user)
    return Response(
        qr_png(short_link(request, code.split("-", 1)[-1]), scale=scale),
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="eventflow-badge-{code}.png"'},
    )


@router.get("/me/qr.svg", include_in_schema=False)
def my_profile_qr_svg(
    request: Request,
    scale: int = 6,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    from fastapi.responses import Response

    from app.services.profile_service import ensure_public_code
    from app.services.qr_service import qr_svg

    code = ensure_public_code(db, user)
    return Response(qr_svg(short_link(request, code.split("-", 1)[-1]), scale=scale), media_type="image/svg+xml")