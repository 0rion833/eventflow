"""Спец-ID профиля: короткий публичный код участника (EF-7K3M9Q).

Зачем: в списках участников и на бейдже нельзя светить e-mail/внутренний id.
Код читается человеком, не содержит похожих символов (0/O, 1/I/L).
"""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User

# без 0, O, 1, I, L — чтобы код нельзя было «прочитать неправильно»
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LEN = 6


def generate_public_code(db: Session) -> str:
    """EF-XXXXXX, гарантированно уникальный в таблице users."""
    for _ in range(50):
        body = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))
        code = f"EF-{body}"
        exists = db.scalar(select(User.id).where(User.public_code == code))
        if exists is None:
            return code
    raise RuntimeError("Не удалось сгенерировать уникальный код профиля")


def ensure_public_code(db: Session, user: User) -> str:
    """Код есть у всех: у старых пользователей досоздаём при первом обращении."""
    if not user.public_code:
        user.public_code = generate_public_code(db)
        db.commit()
        db.refresh(user)
    return user.public_code


def find_by_public_code(db: Session, code: str) -> User | None:
    return db.scalar(select(User).where(User.public_code == code.strip().upper()))