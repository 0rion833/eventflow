"""Очистка проекта EventFlow от временных файлов.

Использование:
    python clean.py                # __pycache__, *.pyc, кеши pytest/mypy/ruff, coverage
    python clean.py --dry-run      # показать, что будет удалено, и ничего не трогать
    python clean.py --logs         # плюс *.log (например _uvicorn.log)
    python clean.py --all          # плюс front/dist и .demo_render
    python clean.py --all --deep   # плюс front/node_modules (потребует npm install)

Виртуальные окружения (.venv, .venv313, venv), .git и data/ не трогаются.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

JUNK_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".ipynb_checkpoints",
    "htmlcov",
}

JUNK_FILE_PATTERNS = (
    "*.pyc",
    "*.pyo",
    "*.pyd",
    ".coverage",
    "coverage.xml",
    "*.tsbuildinfo",
)

LOG_PATTERNS = ("*.log",)

EXTRA_DIRS = ("front/dist", ".demo_render")

SKIP_TRAVERSAL = {".git", ".venv", ".venv313", "venv", "node_modules", ".hg", ".svn"}


def _human(size: int) -> str:
    value = float(size)
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if value < 1024 or unit == "ГБ":
            return f"{value:.1f} {unit}" if unit != "Б" else f"{int(value)} {unit}"
        value /= 1024
    return f"{value:.1f} ГБ"


def _size(path: Path) -> int:
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def _remove(path: Path) -> None:
    def _on_error(func, p, exc_info):
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            raise

    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, onerror=_on_error)
    else:
        try:
            path.unlink()
        except PermissionError:
            os.chmod(path, 0o700)
            path.unlink()


def collect(logs: bool, extra: bool, deep: bool) -> list[Path]:
    targets: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(ROOT):
        current = Path(dirpath)
        keep: list[str] = []
        for name in dirnames:
            if name in SKIP_TRAVERSAL:
                continue
            if name in JUNK_DIRS:
                targets.append(current / name)
                continue
            keep.append(name)
        dirnames[:] = keep

        for name in filenames:
            path = current / name
            if any(path.match(pattern) for pattern in JUNK_FILE_PATTERNS):
                targets.append(path)
            elif logs and any(path.match(pattern) for pattern in LOG_PATTERNS):
                targets.append(path)

    if extra:
        for rel in EXTRA_DIRS:
            path = ROOT / rel
            if path.exists():
                targets.append(path)

    if deep:
        path = ROOT / "front" / "node_modules"
        if path.exists():
            targets.append(path)

    unique: list[Path] = []
    seen: set[Path] = set()
    for path in targets:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        unique.append(path)
    return unique


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Очистка проекта EventFlow от временных файлов.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--dry-run", action="store_true", help="только показать, ничего не удалять")
    parser.add_argument("--logs", action="store_true", help="удалить *.log")
    parser.add_argument("--all", action="store_true", help="плюс front/dist и .demo_render")
    parser.add_argument("--deep", action="store_true", help="плюс front/node_modules")
    parser.add_argument("--quiet", action="store_true", help="не печатать каждый путь")
    args = parser.parse_args(argv)

    targets = collect(args.logs, args.all, args.deep)
    if not targets:
        print("Нечего удалять — проект уже чистый.")
        return 0

    total = 0
    removed = 0
    errors: list[tuple[Path, str]] = []

    for path in targets:
        size = _size(path)
        rel = path.relative_to(ROOT)
        if args.dry_run:
            total += size
            if not args.quiet:
                print(f"  {rel}  ({_human(size)})")
            continue
        try:
            _remove(path)
        except OSError as exc:
            errors.append((rel, str(exc)))
            continue
        total += size
        removed += 1
        if not args.quiet:
            print(f"  удалено: {rel}  ({_human(size)})")

    if args.dry_run:
        print(f"\nБудет удалено: {len(targets)} объектов, {_human(total)}. Запусти без --dry-run.")
        return 0

    print(f"\nУдалено: {removed} из {len(targets)} объектов, освобождено {_human(total)}.")
    if errors:
        print(f"Не удалось удалить {len(errors)}:")
        for rel, message in errors:
            print(f"  {rel}: {message}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
