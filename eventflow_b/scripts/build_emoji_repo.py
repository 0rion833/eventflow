"""Материализует эмодзи-репозиторий внутри проекта: static/emoji/.

Кладёт рядом с бекендом настоящие файлы — фронт может брать их напрямую
(`<img src="/static/emoji/fire.svg">`) без обращения к API, а папку
`static/emoji` можно закоммитить/скопировать как отдельный репозиторий.

Запуск:  .venv\\Scripts\\python.exe scripts\\build_emoji_repo.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services import emoji_service  # noqa: E402

out_dir = ROOT / "static" / "emoji"
out_dir.mkdir(parents=True, exist_ok=True)

for item in emoji_service.EMOJI:
    (out_dir / f"{item['code']}.svg").write_text(
        emoji_service.animated_svg(item["code"], size=64), encoding="utf-8"
    )

catalog = [
    {
        "code": e["code"],
        "char": e["char"],
        "name": e["name"],
        "animation": e["animation"],
        "github_style": f":{e['code']}:",
        "file": f"{e['code']}.svg",
    }
    for e in emoji_service.EMOJI
]
(out_dir / "catalog.json").write_text(
    json.dumps({"count": len(catalog), "emoji": catalog}, ensure_ascii=False, indent=2),
    encoding="utf-8",
)

(out_dir / "README.md").write_text(
    "# EventFlow emoji\n\n"
    "Анимированные SVG-эмодзи (анимация внутри файла, SMIL — интернет не нужен).\n\n"
    "## Использование\n\n"
    "```html\n"
    '<img src="/static/emoji/fire.svg" width="32" height="32" alt="огонь">\n'
    "```\n\n"
    "В приложении тот же набор доступен через API:\n\n"
    "- `GET /api/v1/emoji` — каталог (каждый элемент содержит inline-SVG и data-URI);\n"
    "- `GET /api/v1/emoji/{code}.svg` — одна картинка;\n"
    "- `GET /api/v1/emoji/pack.zip` — скачать весь набор.\n\n"
    "## Обновление\n\n"
    "```powershell\n"
    ".venv\\Scripts\\python.exe scripts\\build_emoji_repo.py\n"
    "```\n",
    encoding="utf-8",
)

files = sorted(p.name for p in out_dir.iterdir())
print(f"emoji repo: {out_dir}")
print(f"files: {len(files)} (svg={len([f for f in files if f.endswith('.svg')])})")
print("sample:", files[:5])