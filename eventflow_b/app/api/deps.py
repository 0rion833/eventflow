"""Зависимости FastAPI: текущий пользователь и проверка ролей.

Роли: guest — гость (смотрит), user — участник (записывается),
      admin — организатор (управляет мероприятиями).
"""

from typing import Optional

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)


def _subject_id(data: dict) -> Optional[int]:
    """Достать id пользователя из payload.

    Раньше здесь был int(data["sub"]) — токен без sub или с мусором в sub
    ронял запрос в 500. Теперь это просто «не авторизован».
    """
    raw = data.get("sub")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def get_current_user(
    cred: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Обязательная авторизация: без валидного токена — 401."""
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется авторизация")
    data = decode_access_token(cred.credentials)
    if data is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный или истёкший токен")
    user_id = _subject_id(data)
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный токен")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return user


def get_optional_user(
    cred: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Необязательная авторизация: гость без токена тоже проходит."""
    if cred is None:
        return None
    data = decode_access_token(cred.credentials)
    if data is None:
        return None
    user_id = _subject_id(data)
    if user_id is None:
        return None
    return db.get(User, user_id)


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Только организатор (admin): создаёт/меняет мероприятия."""
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Только организатор")
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    """Запись возможна для участника и организатора, но не для гостя."""
    if user.role == "guest":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Гость не может записываться — зарегистрируйтесь")
    return user


def get_event_access_token(
    request: Request,
    x_access_token: str | None = Header(default=None, alias="X-Access-Token"),
) -> str | None:
    """Токен-приглашение приватного события.

    Предпочтительный способ — заголовок X-Access-Token: query-параметр попадает
    в историю браузера, логи прокси и CDN. Query оставляем как запасной вариант
    для старых ссылок, curl и тестов.
    """
    if x_access_token:
        return x_access_token.strip() or None
    return request.query_params.get("access_token")