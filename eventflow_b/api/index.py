"""Точка входа для Vercel (Python serverless).

Vercel ищет в файле переменную ASGI-приложения. Корень проекта добавляем в
sys.path, чтобы пакет `app` импортировался так же, как локально.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.responses import JSONResponse  # noqa: E402

from app.main import app  # noqa: E402


@app.middleware("http")
async def _probe_path(request, call_next):
    response = await call_next(request)
    if response.status_code == 404:
        return JSONResponse(
            {
                "probe": True,
                "seen_path": request.scope.get("path"),
                "root_path": request.scope.get("root_path"),
                "url": str(request.url),
            }
        )
    return response
