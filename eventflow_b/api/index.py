"""Точка входа для Vercel (Python serverless).

Vercel ищет в файле переменную ASGI-приложения. Корень проекта добавляем в
sys.path, чтобы пакет `app` импортировался так же, как локально.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402,F401  (Vercel берёт эту переменную)
