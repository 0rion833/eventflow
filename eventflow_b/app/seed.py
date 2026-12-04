"""Демо-данные: организатор, мероприятие, залы, активности.

Запуск:  python -m app.seed
"""

from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import engine
from app.models import Activity, Event, EventBlock, Room, User
from app.services.profile_service import generate_public_code


def seed(db: Session) -> None:
    org = db.scalar(select(User).where(User.email == "organizer@eventflow.ru"))
    if org is None:
        org = User(
            username="organizer",
            email="organizer@eventflow.ru",
            org_name="EventFlow Демо",
            full_name="Организатор",
            password_hash=hash_password("organizer123"),
            role="admin",
            # Демо-организатор сразу «Организатор+»: в реальной жизни флаг
            # выдаёт только локальная админка на 127.0.0.1:12000.
            organizer_plus=True,
            bio="Демо-организатор EventFlow: хакатоны, лекции и встречи.",
            public_code=generate_public_code(db),
        )
        db.add(org)
        db.flush()

    if db.scalar(select(Event).where(Event.title == "Хакатон EventFlow 2026")) is None:
        now = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
        event = Event(
            organizer_id=org.id,
            title="Хакатон EventFlow 2026",
            description="Демо-мероприятие для защиты: расписание, регистрация, лист ожидания.",
            address="Москва, ул. Тверская, 7",
            starts_at=now,
            ends_at=now + timedelta(days=3, hours=8),
            is_published=True,
            is_private=False,
            scale="huge",  # демо: 10 000 участников, нужен «Организатор+»
        )
        db.add(event)
        db.flush()

        room_a = Room(event_id=event.id, name="Аудитория 101", venue_type="auditorium",
                      floor="1 этаж", capacity=100)
        room_c = Room(event_id=event.id, name="Конференц-зал", venue_type="conference",
                      floor="2 этаж", capacity=150)
        room_city = Room(event_id=event.id, name="Главная сцена", venue_type="city",
                         floor="Площадь у главного входа", capacity=10000)
        db.add_all([room_a, room_c, room_city])
        db.flush()

        db.add_all(
            [
                Activity(event_id=event.id, room_id=room_a.id, title="Открытие и вступление",
                         starts_at=now, ends_at=now + timedelta(hours=1), capacity=100),
                Activity(event_id=event.id, room_id=room_c.id, title="Лекция: FastAPI для начинающих",
                         starts_at=now + timedelta(hours=1, minutes=30), ends_at=now + timedelta(hours=2, minutes=30), capacity=150),
                Activity(event_id=event.id, room_id=room_city.id, title="Демо проектов (защита)",
                         starts_at=now + timedelta(hours=3), ends_at=now + timedelta(hours=4), capacity=10000),
                Activity(event_id=event.id, room_id=room_a.id, title="Воркшоп по React",
                         starts_at=now + timedelta(days=1, hours=2), ends_at=now + timedelta(days=1, hours=3), capacity=50),
            ]
        )

        # План первого дня: каркас 09:00–18:00 с обедом
        day = now.date()
        preset = [
            ("Регистрация участников", "registration", "09:00", "10:00"),
            ("Открытие мероприятия", "opening", "10:00", "10:30"),
            ("Утренние сессии", "session", "10:30", "13:00"),
            ("Обед", "lunch", "13:00", "14:00"),
            ("Дневные сессии", "session", "14:00", "17:00"),
            ("Подведение итогов", "closing", "17:00", "18:00"),
        ]
        for position, (title, kind, start, end) in enumerate(preset):
            db.add(
                EventBlock(
                    event_id=event.id,
                    title=title,
                    kind=kind,
                    starts_at=datetime.combine(day, time.fromisoformat(start)),
                    ends_at=datetime.combine(day, time.fromisoformat(end)),
                    position=position,
                )
            )

        db.commit()
        print("Демо-данные добавлены:")
        print(f"  Организатор: organizer@eventflow.ru / organizer123")
        print(f"  Код организатора (для регистрации): {settings.organizer_invite_code}")


if __name__ == "__main__":
    with engine.connect() as conn:
        with Session(engine) as session:
            seed(session)
    print("Готово. Запустите: uvicorn app.main:app --reload")