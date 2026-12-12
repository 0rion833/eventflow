"""Схемы ИИ-помощника: запрос, ответ, JSON-контракт модели.

Контракт ответа модели (`AssistantAnswer`) намеренно узкий: модель не может
вернуть произвольную структуру, а сервер проверяет и нормализует её перед
отдачей клиенту. Так фронт не зависит от конкретной модели, а смена
провайдера не ломает интерфейс.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Что помощник может предложить сделать: кнопки-действия на фронте.
ACTION_KINDS = ("open_event", "open_program", "create_event", "open_schedule", "open_admin")


class ChatAsk(BaseModel):
    """Вопрос помощнику.

    `event_id` — контекст мероприятия: организатор спрашивает про своё
    событие, участник — про конкретное. Сервер сам проверяет доступ.
    """

    message: str = Field(min_length=1, max_length=2000)
    event_id: int | None = Field(default=None, ge=1)
    # Клиент может попросить не сохранять диалог (приватный вопрос).
    save: bool = True

    @field_validator("message")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Пустой вопрос")
        return text


class ChatAction(BaseModel):
    """Кнопка-действие под ответом помощника."""

    kind: str = "open_program"
    label: str = Field(default="", max_length=60)
    event_id: int | None = None
    url: str | None = Field(default=None, max_length=300)


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    source: str = "user"
    created_at: datetime


class ChatThreadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int | None = None
    title: str
    updated_at: datetime


class ChatHistory(BaseModel):
    """История диалога: последние сообщения (старые сверху)."""

    thread_id: int | None = None
    event_id: int | None = None
    messages: list[ChatMessageRead] = []
    # Сколько сообщений всего (для «показать ещё»).
    total: int = 0


class ChatReply(BaseModel):
    """Ответ помощника клиенту.

    `source` честно говорит, кто ответил: `model` — реальная модель через
    API провайдера, `fallback` — офлайн-ответ по данным БД (модель не
    настроена или не ответила вовремя).
    """

    thread_id: int | None = None
    message: ChatMessageRead | None = None
    answer: str
    source: str = "fallback"
    actions: list[ChatAction] = []
    # Роль спрашивающего и подсказки, которые получила модель.
    role: str = "user"
    model: str | None = None
    # Сколько миллисекунд занял ответ (для отладки и логов).
    elapsed_ms: int = 0


class AssistantAnswer(BaseModel):
    """JSON-контракт ответа модели (structured output).

    Модель обязана вернуть объект именно такой формы: короткий текст ответа
    и, при необходимости, список действий. Всё остальное отбрасывается.
    """

    answer: str = Field(min_length=1, max_length=4000)
    actions: list[ChatAction] = Field(default_factory=list, max_length=4)
    # Модель может пометить, что вопрос вне её компетенции.
    out_of_scope: bool = False

    @field_validator("actions")
    @classmethod
    def _known_actions(cls, value: list[ChatAction]) -> list[ChatAction]:
        return [a for a in value if a.kind in ACTION_KINDS][:4]


class ChatStatus(BaseModel):
    """Состояние помощника: настроена ли модель, какие лимиты."""

    enabled: bool
    model: str | None = None
    mode: str = "fallback"  # model | fallback
    rate_limit_per_minute: int = 0
    daily_limit: int = 0
    role: str = "guest"
    suggestions: list[str] = []
