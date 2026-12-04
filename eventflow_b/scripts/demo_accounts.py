"""Демо-аккаунты EventFlow: организатор + участник его мероприятия.

Создаёт (или обновляет) две готовые учётные записи и одно демонстрационное
мероприятие с расписанием на 5–6 ноября 2026, куда участник уже записан.

Идемпотентно: можно запускать сколько угодно раз.
  - пользователи ищутся по почте, пароль/роль/имя приводятся к эталону;
  - демо-мероприятие пересоздаётся (удаляется только оно, по названию);
  - существующие прочие данные не затрагиваются.

Запуск (из eventflow_b):
    .venv\\Scripts\\python.exe scripts\\demo_accounts.py
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import Activity, Event, EventBlock, Registration, Room, User  # noqa: E402
from app.services.profile_service import generate_public_code  # noqa: E402

ORGANIZER = {
    "email": "org.demo@eventflow.ru",
    "password": "orgdemo123",
    "username": "orgdemo",
    "full_name": "Организатор Демо",
    "org_name": "EventFlow Демо",
    "role": "admin",
}

PARTICIPANT = {
    "email": "user.demo@eventflow.ru",
    "password": "userdemo123",
    "username": "userdemo",
    "full_name": "Иван Участников",
    "org_name": None,
    "role": "user",
}

EVENT_TITLE = "Демо: Хакатон EventFlow 2026"

DAY1 = datetime(2026, 11, 5)
DAY2 = datetime(2026, 11, 6)


def upsert_user(db, spec: dict) -> User:
    """Найти пользователя по почте и привести к эталонным данным."""
    user = db.query(User).filter(User.email == spec["email"]).one_or_none()
    if user is None:
        user = User(
            email=spec["email"],
            username=spec["username"],
            full_name=spec["full_name"],
            org_name=spec["org_name"],
            role=spec["role"],
            password_hash=hash_password(spec["password"]),
            public_code=generate_public_code(db),
        )
        db.add(user)
        db.flush()
    else:
        user.username = spec["username"]
        user.full_name = spec["full_name"]
        user.org_name = spec["org_name"]
        user.role = spec["role"]
        # пароль сбрасываем на известный, чтобы вход точно сработал
        user.password_hash = hash_password(spec["password"])
        if not user.public_code:
            user.public_code = generate_public_code(db)
    return user


def build_event(db, organizer: User) -> Event:
    """Пересоздать демо-мероприятие с залами, активностями и планом дня."""
    old = (
        db.query(Event)
        .filter(Event.title == EVENT_TITLE, Event.organizer_id == organizer.id)
        .all()
    )
    for event in old:
        db.delete(event)  # каскадом уходят залы, активности, блоки, записи
    db.flush()

    event = Event(
        organizer_id=organizer.id,
        title=EVENT_TITLE,
        description=(
            "Двухдневный хакатон: открытие, воркшопы, работа над проектами и защита. "
            "Демо-мероприятие для проверки записи, QR-входа и аналитики."
        ),
        address="Москва, ул. Тверская, 7",
        starts_at=DAY1.replace(hour=9),
        ends_at=DAY2.replace(hour=18),
        is_private=False,
        is_published=True,
    )
    db.add(event)
    db.flush()

    auditorium = Room(event_id=event.id, name="Аудитория 101", venue_type="auditorium", capacity=100)
    conference = Room(event_id=event.id, name="Конференц-зал", venue_type="conference", capacity=60)
    stage = Room(event_id=event.id, name="Главная сцена", venue_type="city", capacity=200)
    db.add_all([auditorium, conference, stage])
    db.flush()

    activities = [
        # день 1
        Activity(
            event_id=event.id,
            room_id=auditorium.id,
            title="Открытие хакатона",
            description="Приветствие, регламент, распределение по командам.",
            starts_at=DAY1.replace(hour=10),
            ends_at=DAY1.replace(hour=10, minute=30),
            capacity=100,
        ),
        Activity(
            event_id=event.id,
            room_id=conference.id,
            title="Практика: FastAPI за час",
            description="Пишем первый эндпоинт, разбираем зависимости и валидацию.",
            starts_at=DAY1.replace(hour=11),
            ends_at=DAY1.replace(hour=12, minute=30),
            capacity=60,
        ),
        Activity(
            event_id=event.id,
            room_id=auditorium.id,
            title="Воркшоп по React",
            description="Компоненты, хуки, состояние — на живом примере.",
            starts_at=DAY1.replace(hour=14),
            ends_at=DAY1.replace(hour=16),
            capacity=30,
        ),
        # день 2
        Activity(
            event_id=event.id,
            room_id=stage.id,
            title="Хакатон: работа над проектами",
            description="Команды собирают прототипы, менторы помогают.",
            starts_at=DAY2.replace(hour=10),
            ends_at=DAY2.replace(hour=12),
            capacity=200,
        ),
        Activity(
            event_id=event.id,
            room_id=stage.id,
            title="Защита проектов",
            description="Каждая команда показывает демо и отвечает на вопросы.",
            starts_at=DAY2.replace(hour=13),
            ends_at=DAY2.replace(hour=15),
            capacity=200,
        ),
        Activity(
            event_id=event.id,
            room_id=auditorium.id,
            title="Награждение",
            description="Итоги, призы, обратная связь.",
            starts_at=DAY2.replace(hour=16),
            ends_at=DAY2.replace(hour=17),
            capacity=100,
        ),
    ]
    db.add_all(activities)

    # План дня (каркас) для обоих дней: регистрация, открытие, сессии, обед, закрытие.
    # Времена задаём часами и минутами: блоки нулевой длины запрещены CHECK-ом.
    preset = [
        ("Регистрация участников", "registration", (9, 0), (10, 0)),
        ("Открытие мероприятия", "opening", (10, 0), (10, 30)),
        ("Утренние сессии", "session", (10, 30), (13, 0)),
        ("Обед", "lunch", (13, 0), (14, 0)),
        ("Дневные сессии", "session", (14, 0), (17, 0)),
        ("Подведение итогов", "closing", (17, 0), (18, 0)),
    ]
    for day in (DAY1, DAY2):
        for position, (title, kind, start, end) in enumerate(preset):
            db.add(
                EventBlock(
                    event_id=event.id,
                    title=title,
                    kind=kind,
                    description=None,
                    starts_at=day.replace(hour=start[0], minute=start[1]),
                    ends_at=day.replace(hour=end[0], minute=end[1]),
                    position=position,
                )
            )

    db.flush()
    return event


def enroll(db, event: Event, user: User) -> int:
    """Записать участника на все активности мероприятия (если ещё не записан)."""
    added = 0
    activities = db.query(Activity).filter(Activity.event_id == event.id).all()
    for activity in activities:
        exists = (
            db.query(Registration)
            .filter(
                Registration.activity_id == activity.id,
                Registration.user_id == user.id,
            )
            .one_or_none()
        )
        if exists is None:
            db.add(Registration(activity_id=activity.id, user_id=user.id, status="active"))
            added += 1
        elif exists.status != "active":
            exists.status = "active"
            exists.checked_in_at = None
            added += 1
    return added


def main() -> None:
    db = SessionLocal()
    try:
        organizer = upsert_user(db, ORGANIZER)
        participant = upsert_user(db, PARTICIPANT)
        db.commit()

        event = build_event(db, organizer)
        db.commit()

        added = enroll(db, event, participant)
        db.commit()

        activities = db.query(Activity).filter(Activity.event_id == event.id).count()

        print("\n=== Готовые аккаунты ===")
        print(f"Организатор: {ORGANIZER['email']}  /  {ORGANIZER['password']}")
        print(f"Участник:    {PARTICIPANT['email']}  /  {PARTICIPANT['password']}")
        print("\n=== Демо-мероприятие ===")
        print(f"#{event.id}  {event.title}")
        print(f"5 ноября 2026, 09:00 — 6 ноября 2026, 18:00")
        print(f"Активностей: {activities}, записан участник (добавлено записей: {added})")
        print("\nСайт: http://127.0.0.1:8080  ·  API: http://127.0.0.1:8000/docs")
    finally:
        db.close()


if __name__ == "__main__":
    main()
