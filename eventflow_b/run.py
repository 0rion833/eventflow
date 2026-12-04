"""EventFlow — единый запуск: бекенд (8000) + фронт (8080) одной командой.

Что делает:
  1. читает .env (DATABASE_URL и прочие настройки),
  2. выбирает БД: SQLite из data/eventflow.db, либо PostgreSQL с --postgres,
  3. применяет миграции Alembic (если не --no-migrations),
  4. добавляет демо-данные при первом запуске (если не --no-seed),
  5. поднимает БЕКЕНД  — http://0.0.0.0:8000  (API, Swagger на /docs; доступен в локальной сети),
  6. ждёт, пока API ответит на /api/v1/health,
  7. поднимает ФРОНТ   — http://0.0.0.0:8080  (vite dev, прокси /api на бекенд; доступен в локальной сети).

Оба процесса живут вместе; Ctrl+C останавливает оба (вместе с дочерними node).

Примеры:
    python run.py                     # SQLite, бекенд 8000, фронт 8080 (в локальной сети)
    python run.py --host 127.0.0.1    # только этот компьютер
    python run.py --no-front          # только API
    python run.py --postgres          # PostgreSQL из DATABASE_URL
    python run.py --no-reload         # без автоперезагрузки бекенда (продакшен)
    python run.py --port 8100 --front-port 3000
    python run.py --open              # открыть браузер после старта

Правки кода подхватываются без перезапуска:
- бекенд (app/*.py): uvicorn --reload следит за app/ — Python-изменения применяются сами;
- фронт (front/src/*): vite HMR обновляет страницу в браузере мгновенно.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

PROJECT_DIR = Path(__file__).resolve().parent
FRONT_DIR = PROJECT_DIR / "front"

# Порты по умолчанию: бекенд 8000, фронт 8080, локальная админка 12000.
# Локальная админка слушает ТОЛЬКО 127.0.0.1.
DEFAULT_BACKEND_PORT = 8000
DEFAULT_FRONT_PORT = 8080
DEFAULT_LOCAL_ADMIN_PORT = 12000

# Готовые окружения проекта: пробуем по порядку, первое рабочее и используем.
# .venv313 — актуальное рабочее окружение (в .venv битые зависимости
# pydantic_core), поэтому оно идёт первым.
VENV_PYTHONS = (
    PROJECT_DIR / ".venv313" / "Scripts" / "python.exe",
    PROJECT_DIR / ".venv" / "Scripts" / "python.exe",
    PROJECT_DIR / ".venv313" / "bin" / "python",
    PROJECT_DIR / ".venv" / "bin" / "python",
)

POSTGRES_URL = "postgresql+pg8000://postgres:postgres@127.0.0.1:45555/eventflow"
SQLITE_URL = f"sqlite:///{PROJECT_DIR / 'data' / 'eventflow.db'}"

HEALTH_PATH = "/api/v1/health"
HEALTH_TIMEOUT_S = 40


def configure_console() -> None:
    """Не падать на Windows-консоли в cp1251.

    Стандартный stdout на Windows кодируется в cp1251, и любой символ вне неё
    (стрелка, галочка) валит print в UnicodeEncodeError. Заменяем непечатаемое
    на «?» вместо падения — сервер важнее красоты вывода.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


# ── Окружение ───────────────────────────────────────────────────────────

def load_env_file(path: Path) -> None:
    """Подгрузить .env в os.environ, не перетирая уже заданные переменные."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _python_works(path: str) -> bool:
    """Проверить, что интерпретатор реально работает с зависимостями проекта.

    Файл .venv\\Scripts\\python.exe может существовать, но ссылаться на
    удалённый Python (типичная ситуация после переноса папки проекта с другой
    машины) — тогда запуск падает с «did not find executable». Более тонкий
    случай: python запускается, но pydantic_core собран под другую версию —
    тогда падают alembic/uvicorn на импорте. Проверяем импорт нужного модуля.
    """
    probe = (
        "import sys; "
        "import pydantic_core, pydantic_settings, fastapi, sqlalchemy, alembic"
    )
    try:
        result = subprocess.run([path, "-c", probe], capture_output=True, timeout=20)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def resolve_python() -> str:
    """Интерпретатор проекта: первый рабочий venv, иначе текущий.

    Важно: запускать uvicorn/alembic тем же Python, где стоят зависимости.
    """
    for candidate in VENV_PYTHONS:
        if candidate.exists() and _python_works(str(candidate)):
            return str(candidate)
    return sys.executable


def decide_database(use_postgres: bool) -> str:
    """DATABASE_URL из окружения/.env имеет приоритет, иначе SQLite/PostgreSQL."""
    return os.environ.get("DATABASE_URL") or (POSTGRES_URL if use_postgres else SQLITE_URL)


# ── Подготовка БД ───────────────────────────────────────────────────────

def run_migrations(database_url: str, python: str) -> None:
    print("-> применяю миграции Alembic…")
    env = {**os.environ, "DATABASE_URL": database_url}
    code = subprocess.call(
        [python, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_DIR,
        env=env,
    )
    if code != 0:
        print("[x] не удалось применить миграции — запуск остановлен.", file=sys.stderr)
        sys.exit(1)


def ensure_seed(database_url: str, python: str) -> None:
    print("-> проверяю демо-данные…")
    env = {**os.environ, "DATABASE_URL": database_url}
    # Ошибка сида не критична: сервер поднимется и без демо-данных.
    subprocess.call([python, "-m", "app.seed"], cwd=PROJECT_DIR, env=env)


# ── Сеть ────────────────────────────────────────────────────────────────

def connect_host(host: str) -> str:
    """Адрес для проверок: 0.0.0.0/:: слушают всё, стучаться надо на 127.0.0.1."""
    return "127.0.0.1" if host in {"0.0.0.0", "::", ""} else host


def local_ip() -> str | None:
    """IPv4 этого компьютера в локальной сети — для подсказки в консоли."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # UDP-connect пакетов не отправляет: нужен только локальный адрес маршрута.
            sock.connect(("8.8.8.8", 80))
            host = sock.getsockname()[0]
        return host if not host.startswith("127.") else None
    except OSError:
        return None


def port_busy(host: str, port: int) -> bool:
    """Занят ли порт (частый случай: старый vite/uvicorn остался висеть)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((connect_host(host), port)) == 0


def wait_for_health(host: str, port: int, timeout: float = HEALTH_TIMEOUT_S) -> bool:
    """Дождаться, пока API начнёт отвечать.

    Нужно, чтобы vite не проксировал запросы в ещё не поднявшийся uvicorn
    (иначе первые секунды в браузере — 502).
    """
    url = f"http://{connect_host(host)}:{port}{HEALTH_PATH}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if 200 <= response.status < 300:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.4)
    return False


# ── Процессы ────────────────────────────────────────────────────────────

def start_backend(
    python: str,
    host: str,
    port: int,
    database_url: str,
    reload: bool,
    public_base_url: str | None = None,
) -> subprocess.Popen:
    env = {**os.environ, "DATABASE_URL": database_url}
    if public_base_url:
        env["PUBLIC_BASE_URL"] = public_base_url
    cmd = [
        python, "-m", "uvicorn", "app.main:app",
        "--host", host, "--port", str(port),
    ]
    if reload:
        # Автоперезагрузка для разработки: следит за app/ и run.py —
        # правки Python-кода применяются без перезапуска run.py.
        cmd += ["--reload", "--reload-dir", "app", "--reload-dir", str(PROJECT_DIR / "run.py")]
    print(f"-> БЕКЕНД: http://{connect_host(host)}:{port}  (API, /docs — Swagger)")
    return subprocess.Popen(cmd, cwd=PROJECT_DIR, env=env)


def start_local_admin(python: str, port: int, database_url: str) -> subprocess.Popen:
    """Локальная админка «Организатор+» — отдельный процесс на 127.0.0.1."""
    env = {**os.environ, "DATABASE_URL": database_url}
    cmd = [
        python, "-m", "uvicorn", "app.local_admin:app",
        "--host", "127.0.0.1", "--port", str(port),
        "--log-level", "warning",
    ]
    # reload, как у бекенда: правки local_admin.py применяются без перезапуска run.py.
    cmd += ["--reload", "--reload-dir", "app"]
    print(f"-> ЛОКАЛЬНАЯ АДМИНКА: http://127.0.0.1:{port}/  (только этот компьютер, без ключа)")
    return subprocess.Popen(cmd, cwd=PROJECT_DIR, env=env)


def start_frontend(host: str, port: int, backend_host: str, backend_port: int) -> subprocess.Popen:
    """vite dev на нужном порту; адрес бекенда для прокси — через VITE_API_PROXY."""
    print(f"-> ФРОНТ:  http://{connect_host(host)}:{port}  (vite dev, прокси /api)")
    env = {
        **os.environ,
        "VITE_API_PROXY": f"http://{connect_host(backend_host)}:{backend_port}",
    }
    npm = "npm.cmd" if os.name == "nt" else "npm"
    cmd = [npm, "run", "dev", "--", "--host", host, "--port", str(port), "--strictPort"]

    kwargs: dict = {"cwd": FRONT_DIR, "env": env}
    if os.name == "nt":
        # Своя группа процессов, чтобы Ctrl+C не убил родителя раньше времени,
        # а завершение шло через taskkill /T (npm -> node).
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def taskkill_path() -> str | None:
    """Где лежит taskkill (PATH не всегда содержит System32)."""
    found = shutil.which("taskkill")
    if found:
        return found
    candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    return str(candidate) if candidate.exists() else None


def stop_processes(procs: list[subprocess.Popen]) -> None:
    """Остановить процессы и их детей (npm на Windows запускает отдельный node)."""
    killer = taskkill_path() if os.name == "nt" else None

    for proc in procs:
        try:
            if proc.poll() is not None:
                continue
            if killer:
                subprocess.run([killer, "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                proc.terminate()
        except Exception:
            pass

    for proc in procs:
        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


# ── Точка входа ─────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="EventFlow: бекенд на 8000 и фронт на 8080 одним запуском",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", DEFAULT_BACKEND_PORT)),
                        help="порт бекенда")
    parser.add_argument("--front-port", type=int, default=int(os.environ.get("FRONT_PORT", DEFAULT_FRONT_PORT)),
                        help="порт фронта (vite)")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"),
                        help="0.0.0.0 — доступ из локальной сети, 127.0.0.1 — только этот компьютер")
    parser.add_argument("--public-url", default="",
                        help="адрес фронтенда для QR-ссылок, например http://192.168.0.7:8080")
    parser.add_argument("--postgres", action="store_true", help="PostgreSQL вместо SQLite")
    parser.add_argument("--no-migrations", action="store_true", help="не запускать миграции")
    parser.add_argument("--no-seed", action="store_true", help="не добавлять демо-данные")
    parser.add_argument("--no-front", action="store_true", help="только бекенд")
    parser.add_argument("--no-local-admin", action="store_true", help="не запускать локальную админку «Организатор+»")
    parser.add_argument("--local-admin-port", type=int,
                        default=int(os.environ.get("LOCAL_ADMIN_PORT", DEFAULT_LOCAL_ADMIN_PORT)),
                        help="порт локальной админки (только 127.0.0.1)")
    parser.add_argument("--no-reload", action="store_true",
                        help="не перезагружать бекенд при изменении кода (для прода)")
    parser.add_argument("--open", action="store_true", help="открыть фронт в браузере после старта")
    return parser.parse_args()


def main() -> None:
    configure_console()
    args = parse_args()
    load_env_file(PROJECT_DIR / ".env")

    backend_port = args.port
    front_port = args.front_port
    local_admin_port = args.local_admin_port
    python = resolve_python()
    database_url = decide_database(args.postgres)
    base = f"http://{connect_host(args.host)}"
    lan_ip = local_ip() if args.host in {"0.0.0.0", "::", ""} else None
    explicit_public = (args.public_url or os.environ.get("PUBLIC_BASE_URL", "")).strip().rstrip("/")
    if explicit_public:
        # Нормализация: `192.168.0.7:8080` без схемы — тоже валидный адрес.
        # urlparse не увидит хост без схемы и тихо отбросит его, поэтому добавляем.
        if "://" not in explicit_public:
            explicit_public = "http://" + explicit_public
        configured_host = (urlparse(explicit_public).hostname or "").lower()
        if configured_host in {"", "localhost", "127.0.0.1", "::1"}:
            explicit_public = ""

    print("EventFlow")
    print(f"  python: {python}")
    print(f"  база:   {database_url}")
    print(f"  бекенд: {base}:{backend_port}")
    print(f"  фронт:  {'— (--no-front)' if args.no_front else f'{base}:{front_port}'}")
    if explicit_public:
        print(f"  QR-ссылки: {explicit_public}")
    else:
        print("  QR-ссылки: по адресу фронта (порт 8080), иначе из PUBLIC_BASE_URL / --public-url")
    if lan_ip:
        print(f"  в локальной сети: http://{lan_ip}:{front_port}  (API — порт {backend_port})")
    print(
        "  админка Организатор+: "
        + ("— (--no-local-admin)" if args.no_local_admin else f"http://127.0.0.1:{local_admin_port}/")
    )

    if backend_port == front_port:
        print("[x] порты бекенда и фронта совпадают — задайте разные.", file=sys.stderr)
        sys.exit(2)
    if port_busy(args.host, backend_port):
        print(f"[x] порт {backend_port} уже занят. Закройте старый процесс или задайте --port.", file=sys.stderr)
        sys.exit(1)
    if not args.no_front and port_busy(args.host, front_port):
        print(f"[x] порт {front_port} уже занят. Закройте старый vite или задайте --front-port.", file=sys.stderr)
        sys.exit(1)
    local_admin_busy = False
    if not args.no_local_admin:
        if local_admin_port in (backend_port, front_port):
            print("[x] порт локальной админки совпадает с бекендом/фронтом.", file=sys.stderr)
            sys.exit(2)
        if port_busy("127.0.0.1", local_admin_port):
            print(
                f"[!] порт {local_admin_port} занят — локальная админка не запущена. "
                "Закройте старый процесс или задайте --local-admin-port.",
                file=sys.stderr,
            )
            local_admin_busy = True

    if not args.no_migrations:
        run_migrations(database_url, python)
    if not args.no_seed:
        ensure_seed(database_url, python)

    procs: list[subprocess.Popen] = []
    try:
        backend = start_backend(
            python, args.host, backend_port, database_url, not args.no_reload, explicit_public or None
        )
        procs.append(backend)

        if not args.no_local_admin and not local_admin_busy:
            procs.append(start_local_admin(python, local_admin_port, database_url))

        print("-> жду готовности API…", end="", flush=True)
        health_ok = wait_for_health(args.host, backend_port)
        if not health_ok:
            if backend.poll() is not None:
                print(f"\n[x] бекенд завершился с кодом {backend.returncode}. Смотрите вывод выше.", file=sys.stderr)
                return
            print(f"\n[!] API не ответил за {HEALTH_TIMEOUT_S} с — продолжаю запуск фронта.", file=sys.stderr)
        else:
            print(" ok")

        front_started = False
        if args.no_front:
            pass
        elif not (FRONT_DIR / "package.json").exists():
            print(f"[!] нет {FRONT_DIR / 'package.json'} — фронт не запускаю.", file=sys.stderr)
        elif not (FRONT_DIR / "node_modules").exists():
            print(
                "[!] во фронте нет node_modules — фронт не запускаю. Выполните:\n"
                f'    cd "{FRONT_DIR}"\n'
                "    npm install\n"
                "и запустите run.py снова.",
                file=sys.stderr,
            )
        else:
            procs.append(start_frontend(args.host, front_port, args.host, backend_port))
            front_started = True

        print()
        print(f"  API:   {base}:{backend_port}/api/v1/health")
        print(f"  Swagger: {base}:{backend_port}/docs")
        if front_started:
            print(f"  Сайт:  {base}:{front_port}")
        if lan_ip:
            print(f"  API в локальной сети: http://{lan_ip}:{backend_port}/docs")
            if front_started:
                print(f"  Сайт в локальной сети: http://{lan_ip}:{front_port}")
        if not args.no_local_admin and not local_admin_busy:
            print(f"  Админка «Организатор+»: http://127.0.0.1:{local_admin_port}/ (без ключа)")
        print("\n  Ctrl+C — остановить всё.\n")

        if args.open and front_started:
            webbrowser.open(f"{base}:{front_port}")

        # Мониторинг: смерть бекенда — критично, останавливаем всё.
        # Смерть npm.cmd (на Windows он может отдать код, пока node жив) — только предупреждение.
        warned_front = False
        while True:
            time.sleep(1)
            code = backend.poll()
            if code is not None:
                print(f"\n[x] бекенд остановился (код {code}). Завершаю остальные процессы…", file=sys.stderr)
                break
            if front_started and not warned_front and len(procs) > 1:
                front_code = procs[1].poll()
                if front_code is not None and front_code != 0:
                    warned_front = True
                    print(
                        f"\n[!] процесс vite вернул код {front_code} "
                        f"(возможно, node работает отдельно — проверьте {base}:{front_port}).",
                        file=sys.stderr,
                    )
    except KeyboardInterrupt:
        print("\n-> останавливаю процессы…")
    finally:
        stop_processes(procs)
        print("Готово.")


if __name__ == "__main__":
    main()
