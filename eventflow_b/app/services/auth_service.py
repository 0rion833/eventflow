"""Аутентификация: создание пользователей, проверка учётных данных, JWT.

Роут auth.py остаётся тонким: сервис возвращает либо пользователя, либо
строку ошибки — роут превращает её в HTTPException.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
    waste_password_time,
)
from app.models import User
from app.schemas.auth import LoginRequest, RegisterOrganizer, RegisterParticipant


class AuthError(Exception):
    """Ошибка аутентификации: code-строка для HTTP-статуса, message — текст."""

    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.message = message
        self.code = code


def _email_occupied(db: Session, email: str, username: str | None = None) -> bool:
    if username is not None:
        return db.scalar(select(User.id).where((User.email == email) | (User.username == username))) is not None
    return db.scalar(select(User.id).where(User.email == email)) is not None


def _create_user(db: Session, user: User) -> User:
    """Вставить пользователя, превратив гонку за уникальность в понятный 409.

    Проверка `_email_occupied` не атомарна: два параллельных запроса могут
    пройти её одновременно, и второй упадёт на UNIQUE-ограничении. Раньше это
    была ошибка 500 — теперь нормальный конфликт.
    """
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AuthError("Почта или логин уже заняты", 409)
    db.refresh(user)
    return user


def register_participant(db: Session, body: RegisterParticipant) -> User:
    if _email_occupied(db, str(body.email), body.username):
        raise AuthError("Почта или логин уже заняты", 409)
    from app.services.profile_service import generate_public_code

    user = User(
        username=body.username,
        email=str(body.email),
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role="user",
        public_code=generate_public_code(db),
    )
    return _create_user(db, user)


def register_organizer(db: Session, body: RegisterOrganizer, invite_code_ok: bool) -> User:
    if not invite_code_ok:
        raise AuthError("Неверный код организатора", 403)
    if _email_occupied(db, str(body.email)):
        raise AuthError("Почта уже занята", 409)
    from app.services.profile_service import generate_public_code

    user = User(
        username=str(body.email).split("@")[0][:32],
        email=str(body.email),
        org_name=body.org_name,
        password_hash=hash_password(body.password),
        role="admin",
        public_code=generate_public_code(db),
    )
    return _create_user(db, user)


def authenticate(db: Session, body: LoginRequest) -> User:
    user = db.scalar(select(User).where(User.email == str(body.email)))
    if user is None:
        # Тратим столько же времени, сколько на реальную проверку пароля:
        # иначе по времени ответа видно, какие почты зарегистрированы.
        waste_password_time(body.password)
        raise AuthError("Неверная почта или пароль", 401)
    if not verify_password(body.password, user.password_hash):
        raise AuthError("Неверная почта или пароль", 401)
    return user


def issue_token(user: User, db: Session | None = None) -> dict:
    """JWT + роль + профиль — то, что отдаёт /auth/login и /auth/register/*."""
    from app.schemas.auth import TokenResponse, UserRead
    from app.services.profile_service import ensure_public_code

    if db is not None:
        # у пользователей, созданных до появления спец-ID, код появится здесь
        ensure_public_code(db, user)

    return TokenResponse(
        access_token=create_access_token(user.id, user.role),
        role=user.role,
        user=UserRead.model_validate(user),
    )
