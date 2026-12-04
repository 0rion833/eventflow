"""Точка входа для Vercel (Python serverless).

Vercel ищет в файле переменную ASGI-приложения. Корень проекта добавляем в
sys.path, чтобы пакет `app` импортировался так же, как локально.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app as _app  # noqa: E402


async def app(scope, receive, send):
    if scope["type"] == "http" and b"__probe" in scope.get("query_string", b""):
        info = {
            "path": scope.get("path"),
            "root_path": scope.get("root_path"),
            "raw_path": (scope.get("raw_path") or b"").decode("latin-1"),
            "query": (scope.get("query_string") or b"").decode("latin-1"),
            "headers": {
                k.decode("latin-1"): v.decode("latin-1")
                for k, v in scope.get("headers", [])
                if k.startswith(b"x-") or k in (b"host",)
            },
        }
        body = json.dumps(info, ensure_ascii=False).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": body})
        return
    await _app(scope, receive, send)
