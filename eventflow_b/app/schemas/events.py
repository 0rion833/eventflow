"""Схемы мероприятий, залов, активностей."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import EVENT_SCALES, EVENT_STAFF_ROLES, SCALE_LIMITS, SCALE_NAMES, VENUE_LIMITS
from app.schemas.auth import UserPublic

VENUE_NAMES = {
    "auditorium": "Аудитория (до 100)",
    "conference": "Конференц-зал (до 150)",
    "assembly": "Актовый зал (до 150)",
    "city": "Городская площадка (до 10000)",
}


class EventCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    # Ограничение длины: без него в колонку Text можно положить мегабайты.
    description: str | None = Field(default=None, max_length=5000)
    address: str | None = Field(default=None, max_length=255)  # улица/площадка
    # Координаты площадки (необязательно): карта и расстояние участников.
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    starts_at: datetime
    ends_at: datetime
    is_private: bool = False
    is_published: bool = False
    # small (120) / large (500) / huge (10 000 — только организатор+)
    scale: str = "small"

    @field_validator("scale")
    @classmethod
    def _valid_scale(cls, value: str) -> str:
        if value not in EVENT_SCALES:
            raise ValueError(f"Масштаб: {', '.join(EVENT_SCALES)}")
        return value

    @model_validator(mode="after")
    def _both_coords(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Укажите обе координаты: latitude и longitude")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=5000)
    address: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_published: bool | None = None
    scale: str | None = None
    teams_enabled: bool | None = None

    @field_validator("scale")
    @classmethod
    def _valid_scale(cls, value: str | None) -> str | None:
        if value is not None and value not in EVENT_SCALES:
            raise ValueError(f"Масштаб: {', '.join(EVENT_SCALES)}")
        return value

    @model_validator(mode="after")
    def _both_coords(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Укажите обе координаты: latitude и longitude")
        return self


class IcsImportRequest(BaseModel):
    """Тело запроса импорта: текст .ics целиком (файл читает браузер)."""

    ics: str = Field(min_length=1, max_length=1_000_000)


class CopyDayRequest(BaseModel):
    """Копирование программы одного дня в другой день мероприятия."""

    from_date: date
    to_date: date
    copy_blocks: bool = True
    copy_activities: bool = True


class DayInfo(BaseModel):
    """День в расписании мероприятия: дата + активностей в этот день."""

    date: str
    activity_count: int
    capacity_total: int
    registered_total: int


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organizer_id: int
    title: str
    description: str | None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    maps_url: str | None = None  # готовая ссылка на Яндекс.Карты по адресу
    starts_at: datetime
    ends_at: datetime
    is_private: bool
    is_published: bool
    scale: str = "small"
    scale_name: str = ""
    capacity_limit: int = 0
    # Лимит мероприятия считается по уникальным участникам, а не по записям.
    registered_users: int = 0
    seats_left: int = 0
    limit_reached: bool = False
    days_count: int = 0
    days: list[DayInfo] = []
    organizer: UserPublic | None = None
    comments_count: int = 0
    teams_enabled: bool = False
    # Роль текущего пользователя: owner / manager / checker или None.
    my_role: str | None = None


class RoomCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    venue_type: str = "auditorium"
    floor: str | None = Field(default=None, max_length=60)
    capacity: int | None = None  # если не задано — берём лимит типа зала

    def resolved_capacity(self) -> int:
        limit = VENUE_LIMITS.get(self.venue_type, VENUE_LIMITS["auditorium"])
        if self.capacity is None:
            return limit
        if not (1 <= self.capacity <= limit):
            raise ValueError(f"Вместимость для {self.venue_type} должна быть 1..{limit}")
        return self.capacity


class RoomRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    name: str
    venue_type: str
    floor: str | None = None
    capacity: int


class ActivityCreate(BaseModel):
    room_id: int | None = None
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    # Куда приходить: свободный текст, залы больше не нужны.
    place: str | None = Field(default=None, max_length=120)
    starts_at: datetime
    ends_at: datetime
    # Если не задано — берём вместимость зала (или лимит масштаба события).
    capacity: int | None = Field(default=None, gt=0, le=10000)


class ActivityUpdate(BaseModel):
    """Изменение активности без переноса: название, описание, вместимость."""

    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    place: str | None = Field(default=None, max_length=120)
    capacity: int | None = Field(default=None, gt=0, le=10000)


class ActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    room_id: int | None
    room_name: str | None = None
    room_floor: str | None = None
    title: str
    description: str | None
    place: str | None = None
    starts_at: datetime
    ends_at: datetime
    capacity: int
    registered_count: int = 0
    available_seats: int = 0
    waitlist_count: int = 0


class RegistrationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activity_id: int
    user_id: int
    status: str
    checked_in_at: datetime | None


class ParticipantPublic(BaseModel):
    """Участник в панели организатора: без e-mail, только спец-ID профиля."""

    id: int
    username: str
    full_name: str
    public_id: str | None = None  # спец-ID профиля EF-7K3M9Q
    checked_in: bool = False


BLOCK_KIND_NAMES = {
    "registration": "Регистрация",
    "opening": "Открытие",
    "session": "Сессия",
    "break": "Перерыв",
    "lunch": "Обед",
    "closing": "Закрытие",
    "other": "Другое",
}


class BlockCreate(BaseModel):
    """Блок плана дня (каркас расписания): 09:00 открытие, 15:00 обед…"""

    title: str = Field(min_length=2, max_length=180)
    kind: str = "session"
    description: str | None = Field(default=None, max_length=2000)
    starts_at: datetime
    ends_at: datetime
    position: int = 0


class BlockUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    kind: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    position: int | None = None


class BlockRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    title: str
    kind: str
    kind_name: str = ""
    description: str | None = None
    starts_at: datetime
    ends_at: datetime
    position: int = 0


class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    text: str
    created_at: datetime
    user: UserPublic
    can_delete: bool = False


class StaffCreate(BaseModel):
    """Помощник организатора: manager (программа) или checker (QR-вход)."""

    email: str = Field(min_length=3, max_length=255)
    role: str = "checker"

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("Некорректный e-mail")
        return value

    @field_validator("role")
    @classmethod
    def _valid_role(cls, value: str) -> str:
        if value not in EVENT_STAFF_ROLES:
            raise ValueError(f"Роль: {', '.join(EVENT_STAFF_ROLES)}")
        return value


class StaffUpdate(BaseModel):
    role: str

    @field_validator("role")
    @classmethod
    def _valid_role(cls, value: str) -> str:
        if value not in EVENT_STAFF_ROLES:
            raise ValueError(f"Роль: {', '.join(EVENT_STAFF_ROLES)}")
        return value


class StaffRead(BaseModel):
    user_id: int
    email: str
    username: str
    full_name: str
    role: str
    role_name: str = ""


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)


class TeamJoin(BaseModel):
    code: str = Field(min_length=4, max_length=12)

    @field_validator("code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return value.strip().upper()


class TeamMemberRead(BaseModel):
    user_id: int
    username: str
    full_name: str
    role: str


class TeamRead(BaseModel):
    id: int
    event_id: int
    name: str
    captain_id: int
    join_code: str | None = None
    member_count: int = 0
    members: list[TeamMemberRead] = []
    is_mine: bool = False
    my_role: str | None = None