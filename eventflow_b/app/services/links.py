"""Короткие публичные ссылки для QR."""

import socket
from urllib.parse import urlparse

from fastapi import Request

from app.core.config import settings

_LOOPBACK_HOSTS = {"", "localhost", "127.0.0.1", "::1"}


def _loopback(host: str | None) -> bool:
    return (host or "").lower() in _LOOPBACK_HOSTS


def _local_ip() -> str | None:
    """Сетевой IPv4 машины: QR должен открываться с телефона, а не с localhost."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def origin(request: Request) -> str:
    """Хост для QR-ссылки: фронт, который реально открыл пользователь.

    Приоритет:
      1. явно заданный PUBLIC_BASE_URL / --public-url (прод, reverse-proxy),
      2. адрес сайта из Referer/Origin (запрос пришёл со страницы фронта),
      3. хост/IP, на который пришёл запрос, но с портом ФРОНТА (settings.frontend_port),
         а не с портом API — иначе QR из админки ведёт на бекенд (8000) вместо сайта (8080).
    """
    # 1. Явный публичный адрес фронта — главный источник в проде.
    configured = settings.public_base_url.rstrip("/")
    configured_host = urlparse(configured).hostname if configured else ""
    if configured and not _loopback(configured_host):
        return configured

    # 2. Запрос пришёл со страницы сайта — берём её адрес как есть.
    for header in ("origin", "referer"):
        value = request.headers.get(header)
        if not value:
            continue
        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc and not _loopback(parsed.hostname):
            return f"{parsed.scheme}://{parsed.netloc}"

    scheme = request.url.scheme or "http"

    # Порт сайта (фронта) — всегда 8080 по умолчанию, а не порт API-запроса.
    front_port = settings.frontend_port

    # 3. Не-loopback хост запроса (напр. открытый через локальную сеть) — его хост,
    #    но порт фронта.
    request_host = request.url.hostname
    if not _loopback(request_host):
        suffix = f":{front_port}" if front_port not in {80, 443} else ""
        return f"{scheme}://{request_host}{suffix}"

    # 4. Сетевой IP машины + порт фронта (QR открывается с телефона).
    ip = _local_ip()
    if ip:
        suffix = f":{front_port}" if front_port not in {80, 443} else ""
        return f"{scheme}://{ip}{suffix}"

    # 5. Совсем без сети — loopback запроса.
    host = request_host or "localhost"
    suffix = f":{front_port}" if front_port not in {80, 443} else ""
    return f"{scheme}://{host}{suffix}"


def short_link(request: Request, payload: str) -> str:
    """Короткая ссылка /s/… на хосте, доступном с телефона."""
    return f"{origin(request)}/s/{payload}"
