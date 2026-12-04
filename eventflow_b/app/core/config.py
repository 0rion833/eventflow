"""Конфигурация EventFlow (переменные окружения + .env)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Значения по умолчанию: с ними JWT и ссылки-приглашения может подделать кто угодно,
# поэтому при старте печатается предупреждение, если их не заменили в .env.
DEFAULT_SECRET_KEY = "dev-secret-change-me-0123456789abcdefghijklmnop"
DEFAULT_INVITE_CODE = "eventflow-admin-2026"
MIN_SECRET_LEN = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Безопасность
    secret_key: str = DEFAULT_SECRET_KEY
    access_token_expire_minutes: int = 720  # 12 часов

    # Ограничения частоты запросов (0 — выключить). Считается на процесс.
    rate_limit_login_per_minute: int = 30
    rate_limit_register_per_minute: int = 20

    # Доверять ли заголовку X-Forwarded-For при определении IP (для rate-limit).
    # Включайте ТОЛЬКО когда перед приложением стоит ваш прокси (nginx), который
    # перезаписывает этот заголовок. Иначе любой клиент подставит свой
    # X-Forwarded-For и обойдёт лимиты на login/register.
    trust_proxy_headers: bool = False

    # База данных (SQLite для колледжа; можно поменять на PostgreSQL строкой DSN)
    # Пример PostgreSQL: postgresql+pg8000://postgres:postgres@127.0.0.1:45555/eventflow
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'eventflow.db'}"

    # Схема PostgreSQL (если база общая и нужна отдельная схема, например eventflow_v2).
    # Для SQLite не используется.
    pg_schema: str | None = None

    # Пригласительный код организатора (при регистрации с ролью admin)
    organizer_invite_code: str = DEFAULT_INVITE_CODE

    # Требовать ли пригласительный код при регистрации организатора.
    # Сейчас открыто (любой может создать аккаунт организатора) — так удобнее
    # для демонстрации. Включите True, если код обязателен.
    organizer_invite_required: bool = False

    # CORS (фронт поднимается рядом, в проде — твой домен)
    cors_origins: str = (
        "http://localhost:8080,http://127.0.0.1:8080,"
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # Публичный адрес фронтенда (для ссылок-приглашений и QR проверки).
    public_base_url: str = "http://localhost:8080"
    # Порт фронтенда — нужен, если PUBLIC_BASE_URL не задан и QR строится по LAN IP.
    frontend_port: int = 8080

    # Локальная админка «Организатор+»: только 127.0.0.1 и отдельный ключ.
    # Если LOCAL_ADMIN_KEY пуст, ключ генерируется в data/local_admin.key.
    local_admin_key: str = ""
    local_admin_host: str = "127.0.0.1"
    local_admin_port: int = 12000

    @property
    def sqlalchemy_url(self) -> str:
        """DSN для SQLAlchemy.

        Хостинги (Neon, Vercel Postgres) дают ссылку вида
        postgresql://user:pass@host/db?sslmode=require — это формат libpq.
        SQLAlchemy по умолчанию взял бы psycopg2, которого нет в зависимостях,
        а pg8000 не понимает sslmode/channel_binding. Поэтому переводим ссылку
        на драйвер pg8000, а libpq-параметры отбрасываем: SSL включается
        отдельно через connect_args (см. app/db/session.py).
        """
        url = self.database_url
        if url.startswith("sqlite"):
            return url
        if url.startswith("postgres://"):
            url = "postgresql+pg8000://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+pg8000://" + url[len("postgresql://") :]
        if "postgresql+pg8000://" in url and "?" in url:
            base, _, query = url.partition("?")
            kept = [
                part
                for part in query.split("&")
                if part and not part.startswith(("sslmode=", "channel_binding="))
            ]
            url = base + ("?" + "&".join(kept) if kept else "")
        return url

    @property
    def db_uses_ssl(self) -> bool:
        """Нужен ли TLS при подключении к PostgreSQL (облачные базы требуют)."""
        if self.database_url.startswith("sqlite"):
            return False
        return "sslmode=" in self.database_url or "neon.tech" in self.database_url

    @property
    def uses_default_secret(self) -> bool:
        return self.secret_key == DEFAULT_SECRET_KEY or len(self.secret_key) < MIN_SECRET_LEN

    @property
    def uses_default_invite_code(self) -> bool:
        return self.organizer_invite_code == DEFAULT_INVITE_CODE

    def security_warnings(self) -> list[str]:
        """Что не так с настройками безопасности — печатаем в лог при старте."""
        warnings: list[str] = []
        if self.secret_key == DEFAULT_SECRET_KEY:
            warnings.append(
                "SECRET_KEY не изменён: JWT и токены-приглашения можно подделать. "
                'Сгенерируйте ключ: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        elif len(self.secret_key) < MIN_SECRET_LEN:
            warnings.append(f"SECRET_KEY короче {MIN_SECRET_LEN} символов — слишком слабый.")
        if self.uses_default_invite_code:
            warnings.append(
                "ORGANIZER_INVITE_CODE = значение по умолчанию: любой может "
                "зарегистрироваться организатором."
            )
        if self.cors_origins.strip() == "*":
            warnings.append("CORS_ORIGINS = '*': разрешены запросы с любого сайта.")
        return warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def cors_origin_list() -> list[str]:
    return [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
