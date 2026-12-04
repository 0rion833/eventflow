"""Безопасность: пароли (PBKDF2), JWT-токены, hex-токены приватных мероприятий.

- Пароли: pbkdf2_hmac(sha256, 200k итераций) — просто и безопасно.
- JWT: HS256, PyJWT, payload { sub, role, exp }.
- Приватные мероприятия: hex-токен ВЫЧИСЛЯЕТСЯ из secret_key (HMAC),
  в БД не хранится — как API-ключ: знаешь ссылку с токеном — заходишь.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt

from app.core.config import settings

ALGORITHM = "HS256"

# Количество итераций PBKDF2. Пишем числом в хэш, чтобы со временем можно было
# поднять сложность и при этом принимать старые пароли.
PBKDF2_ITERATIONS = 200_000

# Допустимое расхождение часов при проверке JWT (секунды).
_JWT_LEEWAY = 10


# ── Пароли ──────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    """Сверить пароль с хэшем. Битый/чужой формат — просто «не подошло», без 500."""
    try:
        algo, salt, expected = stored.split("$")
        if algo != "pbkdf2":
            return False
        salt_bytes = bytes.fromhex(salt)
    except (ValueError, AttributeError, TypeError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt_bytes, PBKDF2_ITERATIONS).hex()
    return hmac.compare_digest(digest, expected)


def waste_password_time(password: str) -> None:
    """Сжечь столько же времени, сколько занимает проверка пароля.

    Нужно, чтобы «пользователь не найден» и «неверный пароль» отвечали
    одинаково по времени — иначе можно перебирать, какие почты зарегистрированы.
    """
    hashlib.pbkdf2_hmac("sha256", password.encode(), b"eventflow-timing-salt", PBKDF2_ITERATIONS)


# ── JWT ─────────────────────────────────────────────────────────────────

def create_access_token(user_id: int, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    """Проверить подпись и срок токена.

    require=["exp", "sub"] не даёт принять токен без срока действия (раньше
    такой токен был бы вечным) и без идентификатора пользователя.
    """
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
            leeway=_JWT_LEEWAY,
        )
    except jwt.PyJWTError:
        return None


# ── hex-токен приватного мероприятия (не хранится в БД) ─────────────────

def event_access_token(event_id: int) -> str:
    """Детерминированный токен: HMAC(secret, 'event' + id), hex 16 символов.

    Не хранится в БД — при каждом запросе пересчитывается. Отзыв доступа =
    смена secret_key (инвалидирует все токены сразу).
    """
    msg = f"event:{event_id}".encode()
    return hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).hexdigest()[:16]


def verify_event_access_token(event_id: int, token: str) -> bool:
    expected = event_access_token(event_id)
    return hmac.compare_digest(expected, token.lower().strip())


# ── QR-токен для отмечания присутствия ──────────────────────────────────

def qr_token(registration_id: int, user_id: int, activity_id: int) -> str:
    """Токен для QR: `registration_id.sig`. sig = HMAC(secret, reg+user+activity).

    Ничего не хранится: при проверке подпись пересчитывается, а user_id/activity_id
    берутся из записи в БД — это корректно работает даже после рестарта сервера.
    """
    data = f"qr:{registration_id}:{user_id}:{activity_id}".encode()
    sig = hmac.new(settings.secret_key.encode(), data, hashlib.sha256).hexdigest()[:16]
    return f"{registration_id}.{sig}"


def token_registration_id(token: str) -> Optional[int]:
    """Достать reg_id из токена (без проверки — проверка в роуте через БД)."""
    try:
        reg_part, _ = token.split(".", 1)
        return int(reg_part)
    except (ValueError, AttributeError):
        return None


def verify_qr_token(token: str, registration_id: int, user_id: int, activity_id: int) -> bool:
    """Сверить подпись токена с ожидаемыми данными записи."""
    expected = qr_token(registration_id, user_id, activity_id)
    return hmac.compare_digest(expected, token)