"""Схемы Assistant Tools API: запросы/ответы для ИИ-клиента.

ИИ работает с бэкендом по отдельному JWT роли "assistant". Роль в теле
запроса — подсказка для контекста (organizer/participant), но доступ
определяется СКОУПОМ подписанного токена (events:read / events:write),
а не тем, что написала модель. Пользовательские данные (почта, пароли,
записи с персональными данными) в этих ответах отсутствуют: ИИ видит
только мероприятия и их публичную программу.
"""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

# Роли, которые ИИ может указать в JSON. Допустимый набор фиксирован сервером:
# модель не может притвориться человеком или выдумать роль.
ASSISTANT_ROLES = ("organizer", "participant", "guest")

# Скоупы подписанного токена (JWT payload):
#  events:read  — поиск и просмотр публичных мероприятий.
#  events:write — дополнительно создание мероприятий (роль организатора).
SCOPE_READ = "events:read"
SCOPE_WRITE = "events:write"


class AssistantTokenResponse(BaseModel):
    """Выданный токен ИИ (только в ответе на /assistant/token)."""

    token: str
    role: str
    scopes: list[str]
    expires_at: datetime
    # Идентификатор токена для точечного отзыва.
    jti: str | None = None


class AssistantMe(BaseModel):
    """Кто я: роль и права текущего токена ИИ."""

    role: str
    scopes: list[str]
    subject: int = 0
    can_write: bool = False


class AssistantSearchRequest(BaseModel):
    """Поиск мероприятий от имени ИИ.

    `query` — свободный текст: «мероприятия по программированию в казани».
    Сервер сам нормализует слова и ищет по названию и адресу. `limit`
    ограничивает число ответов (плюс небольшая пагинация).
    """

    query: str = Field(min_length=1, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)

    @field_validator("query")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Пустой запрос")
        return value


class AssistantEventItem(BaseModel):
    """Компактное мероприятие для ИИ: всё, что можно показать клиенту.

    Намеренно НЕ содержит organizer_id/email и любые персональные данные.
    `url` — прямая ссылка на страницу мероприятия (для кнопки в чате).
    """

    id: int
    title: str
    description: str | None = None
    address: str | None = None
    city: str | None = None
    starts_at: datetime
    ends_at: datetime
    is_private: bool = False
    scale_name: str = ""
    registered_users: int = 0
    url: str | None = None


class AssistantSearchResponse(BaseModel):
    """Результат поиска: найденные мероприятия + сколько всего подходит."""

    total: int = 0
    items: list[AssistantEventItem] = []
    query: str = ""


class AssistantCreateRequest(BaseModel):
    """Создание мероприятия от имени ИИ (только с scope events:write).

    Требования такие же, как в обычном EventCreate, но без организаторских
    полей: владельцем становится сервисный аккаунт ИИ (пользователь) —
    бэкенд создаёт/находит его, а не доверяет `actor_id` из тела.
    """

    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=5000)
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    starts_at: datetime
    ends_at: datetime
    is_private: bool = False
    is_published: bool = True
    scale: str = "small"

    @field_validator("scale")
    @classmethod
    def _valid_scale(cls, value: str) -> str:
        from app.models import EVENT_SCALES

        if value not in EVENT_SCALES:
            raise ValueError(f"Масштаб: {', '.join(EVENT_SCALES)}")
        return value