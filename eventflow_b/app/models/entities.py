"""ORM-модели EventFlow.

Роли:  guest  — гость (может смотреть),
       user   — участник (записывается),
       admin  — организатор (создаёт мероприятия, ведёт панель).

Организатор+ — это не отдельная роль, а флаг `organizer_plus` у admin:
его выдаёт только локальная админка (127.0.0.1), поэтому обойти лимит
«огромного» мероприятия через публичную регистрацию нельзя.

Масштаб мероприятия (scale) задаёт жёсткий лимит участников:
       small — 120, large — 500, huge — 10 000 (только организатор+).

Типы залов (venue_type) с жёсткими лимитами вместимости:
       auditorium  — аудитория          — до 100
       conference  — конференц-зал      — до 150
       assembly    — актовый зал        — до 150
       city        — городская площадка — до 10000 (лимит, чтобы не ставить 999999…)
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Жёсткие лимиты типов залов — защита от «поставить 999999999999 мест».
VENUE_LIMITS = {
    "auditorium": 100,
    "conference": 150,
    "assembly": 150,
    "city": 10_000,
}
MAX_CAPACITY = 10_000  # глобальный потолок любой вместимости

# Масштаб мероприятия: организатор выбирает «вилку», а не вводит места вручную.
EVENT_SCALES = ("small", "large", "huge")
SCALE_LIMITS = {
    "small": 120,
    "large": 500,
    "huge": 10_000,
}
SCALE_NAMES = {
    "small": "Маленькое",
    "large": "Большое",
    "huge": "Гигантское",
}

# Реакции намеренно ограничены четырьмя «лёгкими» эмодзи: остальной каталог
# остаётся только для текста комментариев.
REACTION_EMOJI = ("🔥", "❤️", "👍", "🎉")

ROLES = ("guest", "user", "admin")
REG_STATUS = ("active", "cancelled")

# Состав организаторов события: владелец + назначенные помощники.
# manager — программа, залы, блоки, аналитика; checker — только QR-вход.
EVENT_STAFF_ROLES = ("manager", "checker")
EVENT_STAFF_NAMES = {"manager": "Менеджер", "checker": "Проверяющий"}

# Команды участников: капитан и обычные участники.
TEAM_ROLES = ("captain", "member")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('guest','user','admin')", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # спец-ID профиля: короткий публичный код вида EF-7K3M9Q (показывается вместо id)
    public_code: Mapped[str | None] = mapped_column(String(16), unique=True, index=True, nullable=True)
    # участник: username+email+full_name; организатор: org_name (title)+email
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    org_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="user")
    # Организатор+ — флаг, который выдаёт ТОЛЬКО локальная админка.
    organizer_plus: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Публичный профиль: аватар (ссылка или data:image), описание, соцсети.
    avatar_url: Mapped[str | None] = mapped_column(String(800), nullable=True)
    bio: Mapped[str | None] = mapped_column(String(600), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    telegram: Mapped[str | None] = mapped_column(String(120), nullable=True)
    vk: Mapped[str | None] = mapped_column(String(255), nullable=True)
    github: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    events: Mapped[list["Event"]] = relationship(back_populates="organizer")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at", name="ck_events_dates"),
        # Список программы: WHERE is_published ORDER BY starts_at.
        Index("ix_events_published_start", "is_published", "starts_at"),
        # «Мои мероприятия»: WHERE organizer_id ORDER BY starts_at.
        Index("ix_events_organizer_start", "organizer_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # адрес площадки: по нему фронт строит ссылку на Яндекс.Карты
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Координаты площадки (необязательно): нужны для карты и расстояний.
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    # hex-токен закрытого мероприятия — НЕ хранится, вычисляется из secret (HMAC)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    # Разрешены ли команды участников на этом мероприятии.
    teams_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # scale: small (120) / large (500) / huge (10 000, нужен организатор+)
    scale: Mapped[str] = mapped_column(String(16), default="small", server_default="small")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    organizer: Mapped["User"] = relationship(back_populates="events")
    rooms: Mapped[list["Room"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    activities: Mapped[list["Activity"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    blocks: Mapped[list["EventBlock"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    staff: Mapped[list["EventStaff"]] = relationship(back_populates="event", cascade="all, delete-orphan")
    teams: Mapped[list["Team"]] = relationship(back_populates="event", cascade="all, delete-orphan")


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("event_id", "name", name="uq_rooms_event_name"),
        CheckConstraint("capacity > 0 AND capacity <= 10000", name="ck_rooms_capacity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    venue_type: Mapped[str] = mapped_column(String(32), default="auditorium")
    # Этаж/крыло — вместо карты у каждой аудитории. Карта одна: по адресу события.
    floor: Mapped[str | None] = mapped_column(String(60), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer)

    event: Mapped["Event"] = relationship(back_populates="rooms")
    activities: Mapped[list["Activity"]] = relationship(back_populates="room")


class Activity(Base):
    __tablename__ = "activities"
    __table_args__ = (
        CheckConstraint("capacity > 0 AND capacity <= 10000", name="ck_activities_capacity"),
        CheckConstraint("starts_at < ends_at", name="ck_activities_dates"),
        Index("ix_activities_event_start", "event_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Свободный текст вместо зала: «Главный зал», «Аудитория 3», «Онлайн».
    place: Mapped[str | None] = mapped_column(String(120), nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    capacity: Mapped[int] = mapped_column(Integer)

    event: Mapped["Event"] = relationship(back_populates="activities")
    room: Mapped["Room | None"] = relationship(back_populates="activities")
    registrations: Mapped[list["Registration"]] = relationship(back_populates="activity", cascade="all, delete-orphan")
    waitlist: Mapped[list["WaitlistEntry"]] = relationship(back_populates="activity", cascade="all, delete-orphan")
    reactions: Mapped[list["Reaction"]] = relationship(back_populates="activity", cascade="all, delete-orphan")


class Registration(Base):
    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint("activity_id", "user_id", name="uq_registrations_activity_user"),
        CheckConstraint("status IN ('active','cancelled')", name="ck_registrations_status"),
        Index("ix_registrations_activity_status", "activity_id", "status"),
        Index("ix_registrations_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    # QR-вход: если организатор отсканировал — отметка присутствия
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    activity: Mapped["Activity"] = relationship(back_populates="registrations")
    user: Mapped["User"] = relationship()


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"
    __table_args__ = (
        UniqueConstraint("activity_id", "user_id", name="uq_waitlist_activity_user"),
        Index("ix_waitlist_activity_created", "activity_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    activity: Mapped["Activity"] = relationship(back_populates="waitlist")
    user: Mapped["User"] = relationship()


BLOCK_KINDS = ("registration", "opening", "session", "break", "lunch", "closing", "other")


class EventBlock(Base):
    """Блок плана дня, который составляет организатор: 09:00 открытие, 15:00 обед…

    Блок — это «каркас дня» (не запись на активность): у него нет вместимости,
    он задаёт ритм мероприятия и показывается участнику в расписании дня.
    """

    __tablename__ = "event_blocks"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at", name="ck_blocks_dates"),
        CheckConstraint(
            "kind IN ('registration','opening','session','break','lunch','closing','other')",
            name="ck_blocks_kind",
        ),
        Index("ix_event_blocks_event_start", "event_id", "starts_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(24), default="session")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    position: Mapped[int] = mapped_column(Integer, default=0)

    event: Mapped["Event"] = relationship(back_populates="blocks")


class Reaction(Base):
    """Эмодзи-реакция участника на активность (как в чатах/GitHub)."""

    __tablename__ = "reactions"
    __table_args__ = (
        UniqueConstraint("activity_id", "user_id", "emoji", name="uq_reactions_activity_user_emoji"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("activities.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    emoji: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    activity: Mapped["Activity"] = relationship(back_populates="reactions")
    user: Mapped["User"] = relationship()


class Comment(Base):
    """Комментарий под мероприятием (плоский список, без вложенности).

    Эмодзи в тексте хранятся как символы: фронт заменяет слова («огонь» → 🔥)
    ещё при вводе, поэтому серверу не нужно знать про короткие коды.
    """

    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint("length(text) > 0", name="ck_comments_text"),
        Index("ix_comments_event_created", "event_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped["Event"] = relationship(back_populates="comments")
    user: Mapped["User"] = relationship()


class EventStaff(Base):
    """Помощник организатора события: manager или checker."""

    __tablename__ = "event_staff"
    __table_args__ = (
        UniqueConstraint("event_id", "user_id", name="uq_event_staff_event_user"),
        CheckConstraint("role IN ('manager','checker')", name="ck_event_staff_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="checker")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped["Event"] = relationship(back_populates="staff")
    user: Mapped["User"] = relationship()


class Team(Base):
    """Команда участников мероприятия."""

    __tablename__ = "teams"
    __table_args__ = (
        UniqueConstraint("event_id", "name", name="uq_teams_event_name"),
        UniqueConstraint("join_code", name="uq_teams_join_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    join_code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    captain_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped["Event"] = relationship(back_populates="teams")
    members: Mapped[list["TeamMember"]] = relationship(
        back_populates="team", cascade="all, delete-orphan"
    )


class TeamMember(Base):
    """Участник команды. Один человек — одна команда на мероприятие."""

    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("event_id", "user_id", name="uq_team_members_event_user"),
        UniqueConstraint("team_id", "user_id", name="uq_team_members_team_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    team: Mapped["Team"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship()


class AdminAuditLog(Base):
    """Журнал действий локальной админки (выдача организатор+, поиск профилей).

    Живёт в той же БД, что и приложение, — историю не потерять при рестарте.
    """

    __tablename__ = "admin_audit_log"
    __table_args__ = (Index("ix_admin_audit_created", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(120), default="local-admin")
    target_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


CHAT_ROLES = ("user", "assistant")


class ChatThread(Base):
    """Диалог с ИИ-помощником.

    Один пользователь — один диалог на контекст: «общий» (без мероприятия)
    или конкретное мероприятие. Ключ `(user_id, event_id)` не даёт смешать
    историю разных событий и утечь данным одного мероприятия в другое.
    """

    __tablename__ = "chat_threads"
    __table_args__ = (
        UniqueConstraint("user_id", "event_id", name="uq_chat_threads_user_event"),
        Index("ix_chat_threads_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # NULL — общий чат помощника (без привязки к мероприятию).
    event_id: Mapped[int | None] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(120), default="Новый диалог")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan"
    )


class ChatMessage(Base):
    """Сообщение диалога: вопрос пользователя или ответ помощника.

    Хранится, чтобы модель видела предыдущие шаги (контекст разговора), а
    пользователь — историю после перезагрузки страницы.
    """

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant')", name="ck_chat_messages_role"),
        Index("ix_chat_messages_thread_created", "thread_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    thread_id: Mapped[int] = mapped_column(
        ForeignKey("chat_threads.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    # Откуда пришёл ответ: model (провайдер ИИ) или fallback (офлайн по БД).
    source: Mapped[str] = mapped_column(String(16), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    thread: Mapped["ChatThread"] = relationship(back_populates="messages")

class LocationPing(Base):
    """Геопозиция участника (только по явному согласию).

    Запись создаётся, когда авторизованный участник сам нажал «Поделиться
    геопозицией» на странице мероприятия. Организатору показываются только
    последние точки людей, записанных на это мероприятие. Старые записи
    удаляются по TTL (LOCATION_RETENTION_DAYS).
    """

    __tablename__ = "location_pings"
    __table_args__ = (
        Index("ix_location_pings_event_created", "event_id", "created_at"),
        Index("ix_location_pings_user_event", "user_id", "event_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), index=True
    )
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    # Точность в метрах (что сообщил браузер); может отсутствовать.
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserLocation(Base):
    """Последняя геопозиция пользователя для рекомендаций (не для организаторов).

    Хранится отдельно от событийных точек: организатор мероприятия её не видит.
    Пользователь может удалить её в любой момент; старые записи чистятся по TTL.
    """

    __tablename__ = "user_locations"
    __table_args__ = (UniqueConstraint("user_id", name="uq_user_locations_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
