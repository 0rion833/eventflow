"""Схемы аутентификации и пользователей."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

USERNAME_RE = r"^[a-zA-Z0-9_.-]{3,32}$"


class RegisterParticipant(BaseModel):
    """Участник: логин, почта, имя, пароль."""

    username: str = Field(pattern=USERNAME_RE)
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class RegisterOrganizer(BaseModel):
    """Организатор: название организации, почта, пароль (+ invite-код, если включён)."""

    org_name: str = Field(min_length=3, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    # Код необязателен: регистрация организатора открыта, пока
    # ORGANIZER_INVITE_REQUIRED не включён в настройках.
    invite_code: str | None = Field(default=None, max_length=64)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    public_code: str | None = None  # спец-ID профиля: EF-7K3M9Q
    username: str
    email: str
    full_name: str = ""
    org_name: str | None = None
    role: str
    organizer_plus: bool = False
    avatar_url: str | None = None
    bio: str | None = None
    website: str | None = None
    telegram: str | None = None
    vk: str | None = None
    github: str | None = None
    created_at: datetime


class ProfileUpdate(BaseModel):
    """Настройки профиля: аватар, описание, соцсети.

    Аватар — ссылка (http(s)/data:image). Файлы не принимаем: загрузка
    картинок без отдельного хранилища — это лишняя поверхность атаки.
    """

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    org_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=800)
    bio: str | None = Field(default=None, max_length=600)
    website: str | None = Field(default=None, max_length=255)
    telegram: str | None = Field(default=None, max_length=120)
    vk: str | None = Field(default=None, max_length=255)
    github: str | None = Field(default=None, max_length=120)


class AvatarUpload(BaseModel):
    """Аватар файлом: браузер уменьшает картинку и присылает data-URL."""

    data: str = Field(min_length=32, max_length=800_000)


class UserPublic(BaseModel):
    """Публичная карточка автора комментария (без e-mail)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    public_code: str | None = None
    username: str
    full_name: str = ""
    org_name: str | None = None
    role: str = "user"
    organizer_plus: bool = False
    avatar_url: str | None = None
    bio: str | None = None


class UserProfilePublic(UserPublic):
    """Публичная страница профиля: описание, соцсети, число мероприятий."""

    website: str | None = None
    telegram: str | None = None
    vk: str | None = None
    github: str | None = None
    created_at: datetime | None = None
    events_count: int = 0


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user: UserRead