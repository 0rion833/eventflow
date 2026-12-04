"""Собирает локальную библиотеку анимированных эмодзи Microsoft Fluent.

Источник: github.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis (APNG,
~3054 файла, ~2 ГБ). В проект кладём уменьшенные копии 48 px с сохранением
анимации — иначе папка станет больше самого проекта.

Что делает:
  1. берёт список файлов через GitHub API;
  2. сопоставляет их с каталогом gemoji (description → aliases → tags);
  3. скачивает совпавшие APNG и уменьшает до 48 px;
  4. кладёт результат в static/vendor/fluent/<code>.png;
  5. пишет static/vendor/fluent/manifest.json (code → файл, категория, имя).

Идемпотентно: готовые файлы пропускаются, скрипт можно докачивать.

Запуск (из eventflow_b):
    .venv\\Scripts\\python.exe scripts\\build_fluent_emoji.py
    .venv\\Scripts\\python.exe scripts\\build_fluent_emoji.py --limit 50 --workers 4
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
GEMOJI_DB = ROOT / "static" / "vendor" / "gemoji" / "db" / "emoji.json"
OUT_DIR = ROOT / "static" / "vendor" / "fluent"
MANIFEST = OUT_DIR / "manifest.json"

REPO = "Tarikul-Islam-Anik/Animated-Fluent-Emojis"
TREE_URL = f"https://api.github.com/repos/{REPO}/git/trees/master?recursive=1"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/master/"

SIZE = 48
MAX_FRAMES = 24
USER_AGENT = "eventflow-emoji-builder"


def normalize(value: str) -> str:
    """«Cat with Tears of Joy» и «cat with tears of joy» → «catwithtearsofjoy»."""
    return re.sub(r"[^a-z0-9]", "", value.lower())


def http_get(url: str, timeout: int = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_fluent_files() -> dict[str, dict]:
    """{normalized_name: {path, size, category, name}} по данным GitHub API."""
    tree = json.loads(http_get(TREE_URL))
    if tree.get("truncated"):
        print("! список файлов обрезан GitHub API", file=sys.stderr)

    found: dict[str, dict] = {}
    for item in tree.get("tree", []):
        path = item.get("path", "")
        if item.get("type") != "blob" or not path.startswith("Emojis/") or not path.lower().endswith(".png"):
            continue
        parts = path.split("/")
        if len(parts) != 3:
            continue
        category, filename = parts[1], parts[2]
        name = Path(filename).stem
        found.setdefault(
            normalize(name),
            {
                "name": name,
                "category": category,
                "path": path,
                "size": item.get("size", 0),
            },
        )
    return found


def match_gemoji(gemoji: list[dict], fluent: dict[str, dict]) -> dict[str, dict]:
    """Сопоставить записи gemoji с файлами Fluent: {code: fluent_entry}."""
    matched: dict[str, dict] = {}
    for entry in gemoji:
        code = (entry.get("aliases") or [None])[0]
        if not code:
            continue
        candidates = [entry.get("description") or "", *(entry.get("aliases") or []), *(entry.get("tags") or [])]
        for candidate in candidates:
            hit = fluent.get(normalize(candidate))
            if hit:
                matched[code] = hit
                break
    return matched


def shrink(src: Path, dst: Path) -> tuple[int, int]:
    """Уменьшить APNG до SIZE×SIZE и сохранить анимированный WebP.

    WebP в 4–5 раз легче APNG при том же виде: это важно, потому что пикер
    показывает десятки картинок разом. Кадры прореживаем до MAX_FRAMES —
    на 48 px разница незаметна, а вес падает вдвое.
    """
    image = Image.open(src)
    total = getattr(image, "n_frames", 1)
    step = max(1, total // MAX_FRAMES)
    indices = list(range(0, total, step))[:MAX_FRAMES]

    pictures = []
    for index in indices:
        image.seek(index)
        pictures.append(image.convert("RGBA").resize((SIZE, SIZE), Image.Resampling.LANCZOS))

    pictures[0].save(
        dst,
        format="WEBP",
        save_all=True,
        append_images=pictures[1:],
        duration=80 * step,
        loop=0,
        quality=72,
        method=4,
    )
    return len(indices), dst.stat().st_size


def build_one(code: str, info: dict, force: bool) -> dict:
    """Скачать и уменьшить один эмодзи. Возвращает запись для манифеста."""
    target = OUT_DIR / f"{code}.webp"
    record = {
        "code": code,
        "name": info["name"],
        "category": info["category"],
        "file": f"{code}.webp",
    }
    if target.exists() and not force:
        record["bytes"] = target.stat().st_size
        record["cached"] = True
        return record

    raw = http_get(RAW_BASE + urllib.parse.quote(info["path"]))
    tmp = OUT_DIR / f".{code}.src.png"
    tmp.write_bytes(raw)
    try:
        frames, size = shrink(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)

    record["frames"] = frames
    record["bytes"] = size
    return record


def _configure_console() -> None:
    """Windows-консоль в cp1251 падает на символах вне кодировки — заменяем их."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


def main() -> None:
    _configure_console()
    parser = argparse.ArgumentParser(description="Сборка локальной библиотеки Fluent Emojis")
    parser.add_argument("--limit", type=int, default=0, help="обработать только N эмодзи (для проверки)")
    parser.add_argument("--workers", type=int, default=4, help="параллельных загрузок")
    parser.add_argument("--force", action="store_true", help="перекачать уже готовые файлы")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("-> читаю каталог gemoji…")
    gemoji = json.loads(GEMOJI_DB.read_text(encoding="utf-8"))

    print("-> получаю список файлов репозитория…")
    fluent = fetch_fluent_files()
    matched = match_gemoji(gemoji, fluent)
    print(f"   файлов в репозитории: {len(fluent)} · сопоставлено с gemoji: {len(matched)}")

    tasks = sorted(matched.items())
    if args.limit:
        tasks = tasks[: args.limit]

    done: list[dict] = []
    failed: list[tuple[str, str]] = []
    started = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(build_one, code, info, args.force): code for code, info in tasks}
        for index, future in enumerate(as_completed(futures), start=1):
            code = futures[future]
            try:
                done.append(future.result())
            except (urllib.error.URLError, OSError, ValueError) as error:
                failed.append((code, str(error)))
            if index % 50 == 0 or index == len(tasks):
                spent = time.time() - started
                print(f"   {index}/{len(tasks)} · {spent:.0f} c", flush=True)

    # Манифест: только то, что реально лежит на диске.
    records = []
    for entry in done:
        target = OUT_DIR / entry["file"]
        if target.exists():
            records.append(
                {
                    "code": entry["code"],
                    "name": entry["name"],
                    "category": entry["category"],
                    "file": entry["file"],
                    "bytes": target.stat().st_size,
                }
            )

    # Сохраняем старое содержимое манифеста, чтобы докачка не теряла данные.
    previous: dict[str, dict] = {}
    if MANIFEST.exists():
        try:
            previous = {item["code"]: item for item in json.loads(MANIFEST.read_text(encoding="utf-8"))["emoji"]}
        except (ValueError, KeyError):
            previous = {}
    merged = {**previous, **{item["code"]: item for item in records}}

    MANIFEST.write_text(
        json.dumps(
            {
                "source": f"https://github.com/{REPO}",
                "license": "Microsoft Fluent Emoji assets; собраны из открытого репозитория (демо/учебное использование)",
                "size": SIZE,
                "count": len(merged),
                "emoji": sorted(merged.values(), key=lambda item: item["code"]),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )

    total_mb = sum(item["bytes"] for item in merged.values()) / 1024 / 1024
    print(f"\nГотово: {len(merged)} эмодзи, {total_mb:.1f} МБ в {OUT_DIR}")
    if failed:
        print(f"Не удалось: {len(failed)} (первые: {failed[:3]})")


if __name__ == "__main__":
    main()
