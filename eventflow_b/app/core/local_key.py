"""Ключ локальной админки: генерируется один раз и хранится вне репозитория.

Ключ нужен потому, что порт 12000 слушает только loopback: браузер не должен
пускать случайные расширения/сайты к выдаче «Организатор+». Значение из
LOCAL_ADMIN_KEY имеет приоритет; иначе читаем/создаём data/local_admin.key.
"""

from __future__ import annotations

import secrets
from pathlib import Path

from app.core.config import BASE_DIR, settings

KEY_FILE = BASE_DIR / "data" / "local_admin.key"
MIN_KEY_LEN = 24


def get_local_admin_key() -> str:
    configured = (settings.local_admin_key or "").strip()
    if len(configured) >= MIN_KEY_LEN:
        return configured

    try:
        stored = KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        stored = ""
    if len(stored) >= MIN_KEY_LEN:
        return stored

    key = secrets.token_urlsafe(36)
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(key + "\n", encoding="utf-8")
    try:
        KEY_FILE.chmod(0o600)
    except OSError:
        pass
    return key


def local_admin_url() -> str:
    host = settings.local_admin_host
    return f"http://{host}:{settings.local_admin_port}/"


def mask_key(key: str) -> str:
    """Показать ключ в логе частично: полный ключ — только в файле."""
    if len(key) <= 10:
        return "***"
    return f"{key[:4]}…{key[-4:]}"


__all__ = ["KEY_FILE", "get_local_admin_key", "local_admin_url", "mask_key"]
