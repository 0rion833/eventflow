"""Контекст для ИИ-помощника: кто спрашивает и что он видит.

Правило: контекст собирается ТОЛЬКО на сервере и только из того, что
пользователю и так разрешено видеть. Клиент не присылает данные о себе —
он присылает лишь `event_id`, а роль, права и содержимое берутся из БД.

Три роли:
- гость (нет токена) — публичная программа;
- участник (user) — программа, свои записи, лист ожидания;
- организатор (admin) — свои мероприятия, программа по дням, загрузка залов.

Данные других людей (почта, пароль) в контекст не попадают никогда.
"""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    Activity,
    Event,
    EventBlock,
    EventStaff,
    Registration,
    Room,
    SCALE_NAMES,
    User,
    WaitlistEntry,
)
from app.services.event_service import (
    event_registered_users,
    event_role,
    scale_limit,
    scale_name,
)
from app.services.reg_service import counts_by_activity

# Подсказки под полем ввода: разные для участника и организатора.
SUGGESTIONS_PARTICIPANT = [
    "Какие мероприятия скоро начнутся?",
    "На что я записан?",
    "Куда пойти в первый день?",
]
SUGGESTIONS_ORGANIZER = [
    "Сколько людей записалось на моё мероприятие?",
    "Что улучшить в программе дня?",
    "Помоги составить план дня",
]
SUGGESTIONS_GUEST = [
    "Какие мероприятия есть?",
    "Как записаться на мероприятие?",
    "Где найти QR-билет?",
]


def _fmt(dt: datetime | None) -> str:
    """Дата для модели: короткий человеческий вид, без часового пояса."""
    if dt is None:
        return "—"
    return dt.strftime("%d.%m.%Y %H:%M")


def _clip(text: str | None, limit: int = 160) -> str:
    """Обрезать длинный текст: контекст модели ограничен по токенам."""
    value = (text or "").strip().replace("\n", " ")
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def role_of(user: User | None) -> str:
    """Роль для промпта: guest / user / admin."""
    if user is None:
        return "guest"
    return user.role if user.role in ("guest", "user", "admin") else "user"


def suggestions_for(role: str) -> list[str]:
    if role == "admin":
        return list(SUGGESTIONS_ORGANIZER)
    if role == "guest":
        return list(SUGGESTIONS_GUEST)
    return list(SUGGESTIONS_PARTICIPANT)


def _public_events(db: Session, limit: int) -> list[str]:
    """Публичная программа: что увидит гость или участник."""
    events = db.scalars(
        select(Event)
        .where(Event.is_published.is_(True))
        .order_by(Event.starts_at)
        .limit(limit)
    ).all()
    lines = []
    for e in events:
        lines.append(
            f"- id={e.id}: «{_clip(e.title, 90)}» · {_fmt(e.starts_at)} – {_fmt(e.ends_at)}"
            f" · адрес: {_clip(e.address, 80) or 'не указан'}"
            f" · масштаб: {scale_name(e)} (до {scale_limit(e)} чел.)"
            f" · записалось: {event_registered_users(db, e.id)}"
            f" · закрытое: {'да' if e.is_private else 'нет'}"
        )
    return lines


def _participant_block(db: Session, user: User) -> list[str]:
    """Что участник уже выбрал: записи и лист ожидания."""
    rows = db.execute(
        select(Activity, Event, Registration)
        .join(Event, Event.id == Activity.event_id)
        .join(Registration, Registration.activity_id == Activity.id)
        .where(Registration.user_id == user.id, Registration.status == "active")
        .order_by(Activity.starts_at)
        .limit(settings.ai_context_items)
    ).all()
    lines = []
    for act, ev, reg in rows:
        lines.append(
            f"- «{_clip(act.title, 70)}» (мероприятие id={ev.id} «{_clip(ev.title, 60)}»)"
            f" · {_fmt(act.starts_at)} · место: {_clip(act.place, 40) or 'не указано'}"
            f" · присутствие: {'отмечено' if reg.checked_in_at else 'не отмечено'}"
        )

    waiting = db.execute(
        select(Activity, Event)
        .join(Event, Event.id == Activity.event_id)
        .join(WaitlistEntry, WaitlistEntry.activity_id == Activity.id)
        .where(WaitlistEntry.user_id == user.id)
        .order_by(Activity.starts_at)
        .limit(10)
    ).all()
    wait_lines = [
        f"- «{_clip(act.title, 70)}» · {_fmt(act.starts_at)}" for act, _ev in waiting
    ]
    if wait_lines:
        lines.append("Лист ожидания:")
        lines.extend(wait_lines)
    return lines


def _organizer_block(db: Session, user: User) -> list[str]:
    """Мероприятия организатора с краткой аналитикой."""
    staff_ids = {
        row.event_id: row.role
        for row in db.scalars(select(EventStaff).where(EventStaff.user_id == user.id)).all()
    }
    events = db.scalars(
        select(Event)
        .where(Event.organizer_id == user.id)
        .order_by(Event.starts_at.desc())
        .limit(settings.ai_context_items)
    ).all()
    lines = []
    for e in events:
        acts = int(
            db.scalar(select(func.count(Activity.id)).where(Activity.event_id == e.id)) or 0
        )
        regs = event_registered_users(db, e.id)
        limit = scale_limit(e)
        lines.append(
            f"- id={e.id}: «{_clip(e.title, 90)}» · {_fmt(e.starts_at)} – {_fmt(e.ends_at)}"
            f" · адрес: {_clip(e.address, 80) or 'не указан'}"
            f" · статус: {'опубликовано' if e.is_published else 'черновик'}"
            f" · масштаб: {SCALE_NAMES.get(e.scale, e.scale)} (потолок {limit})"
            f" · активностей: {acts} · участников: {regs} из {limit}"
            f" ({round(regs * 100 / limit, 1) if limit else 0}%)"
        )
    if staff_ids:
        lines.append(
            "Помощник в чужих мероприятиях: "
            + ", ".join(f"id={eid} ({role})" for eid, role in list(staff_ids.items())[:10])
        )
    return lines


def _event_block(db: Session, event: Event, user: User | None) -> list[str]:
    """Подробности одного мероприятия: дни, активности, залы, загрузка."""
    lines = [
        f"Мероприятие id={event.id}: «{_clip(event.title, 120)}»",
        f"Описание: {_clip(event.description, 400) or 'нет'}",
        f"Когда: {_fmt(event.starts_at)} – {_fmt(event.ends_at)}",
        f"Адрес: {_clip(event.address, 120) or 'не указан'}",
        f"Масштаб: {scale_name(event)} (потолок {scale_limit(event)} чел.), "
        f"участников: {event_registered_users(db, event.id)}",
    ]

    acts = db.scalars(
        select(Activity).where(Activity.event_id == event.id).order_by(Activity.starts_at).limit(60)
    ).all()
    counts = counts_by_activity(db, [a.id for a in acts])
    if acts:
        lines.append("Программа (активности):")
        for a in acts:
            info = counts.get(a.id, {"registered": 0, "waitlisted": 0})
            lines.append(
                f"- «{_clip(a.title, 80)}» · {_fmt(a.starts_at)}–{a.ends_at.strftime('%H:%M')}"
                f" · место: {_clip(a.place, 40) or 'не указано'}"
                f" · записано {info['registered']} из {a.capacity}"
                f" · в листе ожидания {info['waitlisted']}"
            )
    else:
        lines.append("Программа пуста: активностей нет.")

    blocks = db.scalars(
        select(EventBlock).where(EventBlock.event_id == event.id).order_by(EventBlock.starts_at).limit(40)
    ).all()
    if blocks:
        lines.append("План дня (блоки-каркас):")
        for b in blocks:
            lines.append(
                f"- {_fmt(b.starts_at)}–{b.ends_at.strftime('%H:%M')} «{_clip(b.title, 70)}» ({b.kind})"
            )

    rooms = db.scalars(select(Room).where(Room.event_id == event.id).limit(20)).all()
    if rooms:
        lines.append("Залы:")
        for r in rooms:
            lines.append(
                f"- «{_clip(r.name, 50)}» · тип {r.venue_type} · до {r.capacity} чел."
                f" · этаж: {_clip(r.floor, 40) or 'не указан'}"
            )

    if user is not None:
        my = event_role(db, event, user)
        lines.append(f"Роль спрашивающего в этом мероприятии: {my or 'нет доступа к управлению'}")
    return lines


def build_context(db: Session, user: User | None, event_id: int | None) -> dict:
    """Собрать контекст для промпта.

    Возвращает словарь с готовыми текстовыми блоками и метаданными о роли.
    Если мероприятие недоступно пользователю — блок события не добавляется
    (факт недоступности сообщается модели отдельной строкой, без деталей).
    """
    role = role_of(user)
    limit = max(1, settings.ai_context_items)

    parts: list[str] = []
    event: Event | None = None

    if user is not None and role == "admin":
        org_lines = _organizer_block(db, user)
        parts.append("Мероприятия организатора:")
        parts.extend(org_lines or ["- пока нет созданных мероприятий"])

    if user is not None:
        mine = _participant_block(db, user)
        if mine:
            parts.append("Записи пользователя:")
            parts.extend(mine)

    parts.append("Публичная программа (опубликованные мероприятия):")
    public_lines = _public_events(db, limit)
    parts.extend(public_lines or ["- опубликованных мероприятий нет"])

    if event_id is not None:
        event = db.get(Event, event_id)
        if event is None:
            parts.append(f"Мероприятие id={event_id} не найдено.")
        else:
            accessible = not event.is_private or (
                user is not None and (event.organizer_id == user.id or event_role(db, event, user))
            )
            if accessible:
                parts.append("Подробности выбранного мероприятия:")
                parts.extend(_event_block(db, event, user))
            else:
                parts.append(
                    f"Мероприятие id={event_id} закрытое и недоступно этому пользователю: "
                    "не раскрывай его название, адрес и программу."
                )

    return {
        "role": role,
        "event_id": event_id,
        "event": event,
        "text": "\n".join(parts),
        "now": datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M UTC"),
    }
