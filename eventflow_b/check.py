#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EventFlow — проверка компонентов.

Ничего не устанавливает и не скачивает: только проверяет окружение
и подсказывает, чего не хватает.

Запуск:
    .venv313\\Scripts\\python.exe check.py
или
    python check.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent
OK = "  [OK]   "
NO = "  [НЕТ]  "
WARN = "  [!]    "

problems = []
warnings = []


def ok(message):
    print(OK + message)


def bad(message, hint=None):
    print(NO + message)
    if hint:
        print("         -> " + hint)
    problems.append((message, hint))


def warn(message, hint=None):
    print(WARN + message)
    if hint:
        print("         -> " + hint)
    warnings.append((message, hint))


def head(title):
    print()
    print("== " + title + " ==")


def run(cmd, timeout=20):
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return result.returncode, (result.stdout or "").strip(), (result.stderr or "").strip()
    except Exception:
        return 1, "", ""


def python_version(exe):
    code = "import sys; print('.'.join(map(str, sys.version_info[:3])))"
    rc, out, _ = run([str(exe), "-c", code])
    return out if rc == 0 and out else None


def missing_modules(exe):
    code = (
        "import importlib.util\n"
        "mods = ['fastapi','uvicorn','sqlalchemy','alembic','pydantic_core',"
        "'pydantic_settings','jwt','segno','pg8000']\n"
        "print(','.join(m for m in mods if importlib.util.find_spec(m) is None))\n"
    )
    rc, out, _ = run([str(exe), "-c", code])
    if rc != 0:
        return None
    return [m for m in out.split(",") if m]


def find_node():
    bundled = ROOT / "tools" / "node" / "node.exe"
    if bundled.exists():
        return str(bundled)
    return shutil.which("node")


def find_npm(node_exe):
    found = shutil.which("npm.cmd") or shutil.which("npm")
    if found:
        return found
    if node_exe:
        candidate = Path(node_exe).parent / "npm.cmd"
        if candidate.exists():
            return str(candidate)
    return None


print("EventFlow — проверка компонентов")
print("Проект: " + str(ROOT))

head("Файлы проекта")
required = [
    "run.py",
    "requirements.txt",
    "alembic.ini",
    "app/main.py",
    "app/core/config.py",
    "app/seed.py",
    "alembic/env.py",
    "alembic/versions",
    "front/package.json",
    "front/package-lock.json",
    "front/index.html",
    "front/src/main.tsx",
    "static",
]
missing_files = [rel for rel in required if not (ROOT / rel).exists()]
if missing_files:
    for rel in missing_files:
        bad("нет " + rel, "восстанови файл из архива eventflow_b.zip")
else:
    ok("структура проекта на месте")

if (ROOT / "static" / "emoji").exists():
    ok("эмодзи (static/emoji)")
else:
    warn("нет static/emoji — картинки эмодзи не загрузятся",
         "скопируй папку static/emoji из архива")

revisions = []
versions_dir = ROOT / "alembic" / "versions"
if versions_dir.exists():
    revisions = [p for p in versions_dir.glob("*.py") if not p.name.startswith("__")]
if revisions:
    ok("миграций: " + str(len(revisions)))
elif versions_dir.exists():
    bad("в alembic/versions нет миграций",
        "скопируй alembic/versions из архива eventflow_b.zip")

head("Python")
current = ".".join(map(str, sys.version_info[:3]))
if sys.version_info >= (3, 11):
    ok("запущено на Python " + current + " (" + sys.executable + ")")
else:
    warn("запущено на Python " + current + " — нужен 3.11+",
         "поставь Python 3.13: https://www.python.org/downloads/")

venv_py = ROOT / ".venv313" / "Scripts" / "python.exe"
venv_version = python_version(venv_py) if venv_py.exists() else None
if venv_version:
    ok(".venv313 работает (Python " + venv_version + ")")
elif venv_py.exists():
    bad(".venv313 не запускается (другой ПК/диск)",
        "пересоздай: py -3.13 -m venv .venv313; затем "
        ".venv313\\Scripts\\python.exe -m pip install -r requirements.txt")
else:
    bad(".venv313 не найден",
        "создай: py -3.13 -m venv .venv313; затем "
        ".venv313\\Scripts\\python.exe -m pip install -r requirements.txt")

if venv_version:
    probe_exe = venv_py
elif venv_py.exists():
    probe_exe = venv_py
else:
    probe_exe = Path(sys.executable)

if probe_exe.exists():
    absent = missing_modules(probe_exe)
    if absent is None:
        warn("не удалось проверить python-пакеты",
             "запусти: .venv313\\Scripts\\python.exe check.py")
    elif absent:
        bad("нет python-пакетов: " + ", ".join(absent),
            ".venv313\\Scripts\\python.exe -m pip install -r requirements.txt")
    else:
        ok("зависимости бэкенда на месте")

head("Node.js")
node_exe = find_node()
npm_exe = find_npm(node_exe)

if node_exe:
    rc, out, _ = run([node_exe, "-v"])
    version_text = out or ""
    major = None
    if version_text.startswith("v"):
        try:
            major = int(version_text[1:].split(".")[0])
        except ValueError:
            major = None
    if major is not None and major >= 18:
        ok("Node.js " + version_text + " (" + node_exe + ")")
    else:
        bad("Node.js " + (version_text or "?") + " — нужен 18+",
            "поставь LTS: https://nodejs.org/en/download")
else:
    bad("Node.js не найден",
        "скачай LTS: https://nodejs.org/en/download "
        "(или распакуй portable в tools\\node)")

if npm_exe:
    rc, out, _ = run([npm_exe, "-v"])
    ok("npm " + (out or "?") + " (" + npm_exe + ")")
else:
    bad("npm не найден", "npm ставится вместе с Node.js — переустанови LTS")

head("Фронтенд")
if (ROOT / "front" / "node_modules" / "vite" / "package.json").exists():
    ok("front/node_modules на месте")
else:
    bad("front/node_modules отсутствует или неполный",
        "cd front && npm ci")

if (ROOT / "front" / "dist" / "index.html").exists():
    ok("front/dist собран (раздаётся бэкендом)")
else:
    bad("фронт не собран",
        "cd front && npm run build")

head("База и настройки")
env_file = ROOT / ".env"
if env_file.exists():
    try:
        env_text = env_file.read_text(encoding="utf-8", errors="replace")
    except Exception:
        env_text = ""
    if "SECRET_KEY=dev-secret-change-me" in env_text:
        warn("SECRET_KEY по умолчанию (небезопасно)",
             "замени SECRET_KEY в .env на случайную строку")
    elif "SECRET_KEY=" not in env_text:
        warn("в .env нет SECRET_KEY", "добавь SECRET_KEY в .env")
    else:
        ok(".env и SECRET_KEY")
else:
    bad(".env отсутствует",
        "скопируй .env.example в .env и поменяй SECRET_KEY")

db_file = ROOT / "data" / "eventflow.db"
if db_file.exists():
    size_kb = max(1, db_file.stat().st_size // 1024)
    ok("база данных data/eventflow.db (" + str(size_kb) + " КБ)")
else:
    warn("базы пока нет — создастся при первом запуске",
         "миграции применятся сами: python run.py")

print()
if not problems:
    print("ИТОГ: всё на месте — можно запускать python run.py")
    sys.exit(0)

print("ИТОГ: не хватает компонентов — " + str(len(problems)))
print("Что сделать:")
actions = []
for _, hint in problems:
    if hint and hint not in actions:
        actions.append(hint)
for index, action in enumerate(actions, 1):
    print("  " + str(index) + ". " + action)

if warnings:
    print()
    print("Замечания (не блокируют запуск):")
    for message, _ in warnings:
        print("  - " + message)

sys.exit(1)
