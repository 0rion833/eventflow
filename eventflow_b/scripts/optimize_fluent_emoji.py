"""Пережимает уже собранные PNG-эмодзи Fluent в анимированный WebP.

Зачем: APNG на 48 px весит ~70 КБ, анимированный WebP — ~20 КБ при том же
виде. Пикер открывает десятки картинок сразу, поэтому разница заметна.

Скрипт одноразовый (и полезен, если библиотека была собрана старой версией
build_fluent_emoji.py): берёт `static/vendor/fluent/*.png`, прореживает кадры
до 24, пишет `.webp`, удаляет PNG и обновляет `manifest.json`.

Запуск (из eventflow_b):
    .venv\\Scripts\\python.exe scripts\\optimize_fluent_emoji.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "vendor" / "fluent"
MANIFEST = OUT_DIR / "manifest.json"

SIZE = 48
MAX_FRAMES = 24


def convert(png: Path) -> tuple[Path, int]:
    """PNG (APNG) → WebP с прореживанием кадров. Возвращает (путь, байты)."""
    pictures = []
    with Image.open(png) as image:
        total = getattr(image, "n_frames", 1)
        step = max(1, total // MAX_FRAMES)
        indices = list(range(0, total, step))[:MAX_FRAMES]
        for index in indices:
            image.seek(index)
            pictures.append(
                image.convert("RGBA").resize((SIZE, SIZE), Image.Resampling.LANCZOS)
            )

    target = png.with_suffix(".webp")
    pictures[0].save(
        target,
        format="WEBP",
        save_all=True,
        append_images=pictures[1:],
        duration=80 * step,
        loop=0,
        quality=72,
        method=4,
    )
    # Windows не даёт удалить файл, пока его держит Pillow: закрываем заранее.
    png.unlink(missing_ok=True)
    return target, target.stat().st_size


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass

    if not MANIFEST.is_file():
        print("Нет manifest.json — сначала запустите build_fluent_emoji.py")
        return

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = data.get("emoji", [])
    converted = 0
    before = 0
    after = 0

    for entry in entries:
        png = OUT_DIR / entry["file"]
        if not png.is_file() or png.suffix != ".png":
            continue
        before += png.stat().st_size
        target, size = convert(png)
        after += size
        entry["file"] = target.name
        entry["bytes"] = size
        converted += 1
        if converted % 200 == 0:
            print(f"  {converted}…", flush=True)

    data["format"] = "webp"
    data["size"] = SIZE
    data["count"] = len(entries)
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    if converted:
        print(
            f"Пережато {converted} файлов: {before / 1024 / 1024:.1f} МБ → "
            f"{after / 1024 / 1024:.1f} МБ"
        )
    else:
        print("Нечего пережимать: PNG-файлов нет")


if __name__ == "__main__":
    main()
