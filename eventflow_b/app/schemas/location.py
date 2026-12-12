"""Схемы геопозиции участников (только по согласию)."""

from datetime import datetime

from pydantic import BaseModel, Field


class LocationShare(BaseModel):
    """Координаты, которые прислал браузер по кнопке пользователя."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class LocationShareResult(BaseModel):
    """Ответ на отправку точки: расстояние до площадки (если известна)."""

    event_id: int
    latitude: float
    longitude: float
    accuracy: float | None = None
    created_at: datetime
    distance_km: float | None = None
    event_latitude: float | None = None
    event_longitude: float | None = None


class ParticipantLocation(BaseModel):
    """Последняя точка участника для организатора."""

    user_id: int
    public_id: str | None = None
    full_name: str
    username: str
    latitude: float
    longitude: float
    accuracy: float | None = None
    created_at: datetime
    distance_km: float | None = None


class EventLocations(BaseModel):
    """Гео-сводка мероприятия для организатора/менеджера."""

    event_id: int
    latitude: float | None = None
    longitude: float | None = None
    retention_days: int = 0
    items: list[ParticipantLocation] = []


class UserLocationRead(BaseModel):
    """Сохранённая «моя геопозиция» (видит только сам пользователь)."""

    latitude: float
    longitude: float
    accuracy: float | None = None
    updated_at: datetime


class NearbyEventItem(BaseModel):
    """Ближайшее мероприятие: без координат площадки, только расстояние."""

    id: int
    title: str
    address: str | None = None
    starts_at: datetime
    ends_at: datetime
    url: str
    distance_km: float


class NearbyEvents(BaseModel):
    """Рекомендации «рядом со мной»."""

    origin_latitude: float
    origin_longitude: float
    items: list[NearbyEventItem] = []
