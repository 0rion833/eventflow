"""Тесты защитных механизмов: JWT, хэши паролей, лимиты частоты, заголовки.

Отдельный файл, потому что это не бизнес-логика мероприятий, а «периметр»:
сюда же добавляются проверки на регресс, если кто-то ослабит защиту.
"""

import datetime as dt

import jwt
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import ratelimit
from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def _signed(payload: dict) -> str:
    """Подписать произвольный payload тем же ключом, что и приложение."""
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def _request(ip: str = "203.0.113.7") -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": [],
            "client": (ip, 54321),
            "server": ("test", 80),
            "scheme": "http",
        }
    )


# ── JWT ─────────────────────────────────────────────────────────────────

def test_valid_token_roundtrip():
    token = create_access_token(42, "user")
    data = decode_access_token(token)
    assert data is not None
    assert data["sub"] == "42"
    assert data["role"] == "user"


def test_token_without_exp_is_rejected():
    """Раньше токен без срока действия принимался и жил вечно."""
    assert decode_access_token(_signed({"sub": "1", "role": "user"})) is None


def test_token_without_sub_is_rejected():
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
    assert decode_access_token(_signed({"role": "user", "exp": exp})) is None


def test_token_signed_with_other_secret_is_rejected():
    token = jwt.encode(
        {"sub": "1", "role": "admin", "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)},
        "not-our-secret-key-aaaaaaaaaaaaaaaaaaaaaaaa",
        algorithm="HS256",
    )
    assert decode_access_token(token) is None


def test_expired_token_is_rejected():
    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    token = _signed({"sub": "1", "role": "user", "exp": past})
    assert decode_access_token(token) is None


def test_garbage_sub_gives_401_not_500(client):
    """Токен с нечисловым sub раньше ронял запрос в 500 (int() бросал ValueError)."""
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)
    token = _signed({"sub": "not-a-number", "role": "user", "exp": exp})
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


# ── Пароли ──────────────────────────────────────────────────────────────

def test_password_hash_roundtrip():
    stored = hash_password("secret12")
    assert verify_password("secret12", stored) is True
    assert verify_password("secret13", stored) is False


def test_broken_hash_is_false_not_exception():
    """Битый хэш в БД не должен превращаться в 500 при входе."""
    assert verify_password("secret12", "garbage") is False
    assert verify_password("secret12", "pbkdf2$not-hex$abc") is False
    assert verify_password("secret12", "md5$aa$bb") is False
    assert verify_password("secret12", "") is False


def test_hash_is_salted():
    assert hash_password("secret12") != hash_password("secret12")


# ── Ограничение частоты ─────────────────────────────────────────────────

def test_hit_blocks_after_limit():
    ratelimit.reset()
    assert [ratelimit.hit("unit", 3, 60) for _ in range(3)] == [True, True, True]
    assert ratelimit.hit("unit", 3, 60) is False


def test_rate_limit_dependency_raises_429():
    ratelimit.reset()
    dep = ratelimit.rate_limit("dep", 2, 60)
    request = _request("198.51.100.1")
    dep(request)
    dep(request)
    with pytest.raises(HTTPException) as exc:
        dep(request)
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "60"


def test_rate_limit_counts_per_ip():
    ratelimit.reset()
    dep = ratelimit.rate_limit("per-ip", 1, 60)
    dep(_request("198.51.100.2"))
    dep(_request("198.51.100.3"))  # другой IP — свой счётчик
    with pytest.raises(HTTPException):
        dep(_request("198.51.100.2"))


# ── Заголовки и размер запроса ──────────────────────────────────────────

def test_security_headers_present(client):
    r = client.get("/api/v1/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert "camera=(self)" in r.headers["Permissions-Policy"]


def test_api_responses_are_not_cached(client):
    r = client.get("/api/v1/events")
    assert r.headers["Cache-Control"] == "no-store"


def test_huge_body_is_rejected_with_413(client):
    body = b"{" + b"a" * (1024 * 1024 + 64) + b"}"
    r = client.post("/api/v1/auth/login", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_normal_body_still_passes(client):
    r = client.post("/api/v1/auth/login", json={"email": "nobody@mail.ru", "password": "secret12"})
    assert r.status_code == 401  # именно 401, а не 413/500


# ── Эмодзи: неизвестный код и кэш пака ──────────────────────────────────

def test_unknown_emoji_svg_is_404(client):
    """Раньше animated_svg бросал ValueError и клиент получал 500."""
    r = client.get("/api/v1/emoji/this-emoji-does-not-exist.svg")
    assert r.status_code == 404


def test_emoji_pack_is_served_and_cached(client):
    first = client.get("/api/v1/emoji/pack.zip")
    second = client.get("/api/v1/emoji/pack.zip")
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.content == second.content
    assert first.content[:2] == b"PK"  # сигнатура ZIP

