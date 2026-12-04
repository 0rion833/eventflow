"""Регистрации + лист ожидания + QR-вход.

Правила (всё на сервере):
- запись возможна, если есть места и нет пересечения с расписанием участника;
- если мест нет — участник встаёт в лист ожидания (FIFO);
- при отмене/освобождении места первый из листа ожидания сразу попадает в мероприятие;
- повторная запись и пересечение — 409.
"""

import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, get_event_access_token, require_user
from app.core.security import verify_event_access_token
from app.models import Activity, Event, Registration, User, WaitlistEntry
from app.schemas.events import ParticipantPublic, RegistrationRead
from app.services.links import short_link
from app.services.event_service import (
    can_view_event,
    event_registered_users,
    event_role,
    require_checker,
    require_event,
    require_event_role,
    require_manager,
    scale_limit,
)
from app.services.reg_service import (
    active_registered_count,
    remaining_seats,
    user_conflict,
    activity_read,
    promote_from_waitlist,
    utc_now,
    waitlist_positions,
)

router = APIRouter(tags=["registrations"])


def _activity_or_404(db: Session, activity_id: int) -> Activity:
    act = db.get(Activity, activity_id)
    if act is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")
    return act


def _visible_activity_or_404(
    db: Session, activity_id: int, user: User | None, access_token: str | None
) -> Activity:
    """Активность события, которое пользователь может видеть.

    Закрытое (неопубликованное) мероприятие доступно команде или по токену-
    приглашению. Без этого любой авторизованный мог бы записываться на
    активности невидимого события и тянуть его данные через id.
    """
    act = _activity_or_404(db, activity_id)
    event = db.get(Event, act.event_id)
    if event is None or not can_view_event(db, event, user, access_token, verify_event_access_token):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активность не найдена")
    return act


def _activity_with_role(db: Session, activity_id: int, user: User, minimum: str) -> Activity:
    """Активность доступна команде события с нужной ролью (не любому admin)."""
    act = _activity_or_404(db, activity_id)
    event = db.get(Event, act.event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    require_event_role(db, event, user, minimum)
    return act


def _reject_staff(db: Session, act: Activity, user: User) -> None:
    """Команда события не записывается на его активности.

    Роли разделены: владелец и помощники управляют программой и отмечают вход,
    участник — записывается. Иначе в списках участников оказываются они сами
    и статистика загрузки врёт.

    Организатор (role=admin) не записывается НИ НА какие мероприятия — он только
    создаёт и управляет. Запись в чужое событие ему тоже запрещена: иначе
    организатор числился бы участником чужих мероприятий.
    """
    if getattr(user, "role", None) == "admin":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Организатор создаёт и управляет мероприятиями — запись доступна участникам",
        )
    event = db.get(Event, act.event_id)
    if event is not None and event_role(db, event, user) is not None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Вы организатор или помощник мероприятия — запись доступна участникам",
        )


# ── Запись ──────────────────────────────────────────────────────────────

@router.post("/activities/{activity_id}/registrations", status_code=status.HTTP_201_CREATED)
def register(
    activity_id: int,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Записаться на активность (гость не может — только user/admin).

    Гонки: между проверкой мест и вставкой может вклиниться другой запрос.
    Поэтому после вставки пересчитываем занятость в той же транзакции и при
    переполнении откатываемся. Отменённую ранее запись переиспользуем — в
    таблице UNIQUE(activity_id, user_id), вторую строку вставить нельзя.
    """
    act = _visible_activity_or_404(db, activity_id, user, access_token)
    _reject_staff(db, act, user)

    existing = db.scalar(select(Registration).where(
        Registration.activity_id == activity_id, Registration.user_id == user.id
    ))
    if existing is not None and existing.status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже записаны на эту активность")

    # Лимит масштаба — на уникальных участников мероприятия, а не на записи:
    # один человек может посещать несколько активностей, но занимает одно место.
    event = db.get(Event, act.event_id)
    if event is not None:
        already_in_event = db.scalar(
            select(Registration.id)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(
                Activity.event_id == event.id,
                Registration.user_id == user.id,
                Registration.status == "active",
            )
            .limit(1)
        )
        if already_in_event is None and event_registered_users(db, event.id) >= scale_limit(event):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Лимит мероприятия исчерпан ({scale_limit(event)} участников). "
                "Организатор может выбрать больший масштаб.",
            )

    conflict = user_conflict(db, user.id, act.starts_at, act.ends_at)
    if conflict is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Пересечение с активностью «{conflict.title}» в вашем расписании")

    if remaining_seats(db, act) <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Нет свободных мест — встаньте в лист ожидания")

    if existing is not None:
        # Была отмена — возвращаем ту же запись, а не создаём новую.
        existing.status = "active"
        existing.checked_in_at = None
        reg = existing
    else:
        reg = Registration(activity_id=activity_id, user_id=user.id, status="active")
        db.add(reg)

    try:
        db.flush()
        if active_registered_count(db, activity_id) > act.capacity:
            db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "Нет свободных мест — встаньте в лист ожидания")
        # Атомарная проверка лимита события: после flush пересчитываем уникальных
        # участников в той же транзакции. При гонке двух запросов на последнее место
        # второй увидит переполнение и откатится — охраняет от превышения scale_limit.
        if event is not None:
            if event_registered_users(db, event.id) > scale_limit(event):
                db.rollback()
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Лимит мероприятия исчерпан ({scale_limit(event)} участников). "
                    "Организатор может выбрать больший масштаб.",
                )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже записаны на эту активность")

    db.refresh(reg)
    return {"status": "записано", "registration": RegistrationRead.model_validate(reg), "activity": activity_read(db, act)}


# ── Лист ожидания ───────────────────────────────────────────────────────

@router.post("/activities/{activity_id}/waitlist", status_code=status.HTTP_201_CREATED)
def join_waitlist(
    activity_id: int,
    access_token: str | None = Depends(get_event_access_token),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Встать в очередь, если мест нет. FIFO по created_at."""
    act = _visible_activity_or_404(db, activity_id, user, access_token)
    _reject_staff(db, act, user)

    already_registered = db.scalar(select(Registration).where(
        Registration.activity_id == activity_id, Registration.user_id == user.id, Registration.status == "active"
    ))
    if already_registered is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже записаны")

    if remaining_seats(db, act) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Есть свободные места — записывайтесь напрямую")

    entry = db.scalar(select(WaitlistEntry).where(
        WaitlistEntry.activity_id == activity_id, WaitlistEntry.user_id == user.id
    ))
    if entry is not None:
        position = waitlist_positions(db, activity_id).get(entry.id, -1)
        return {"status": "уже в очереди", "position": position}

    entry = WaitlistEntry(activity_id=activity_id, user_id=user.id)
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        # Параллельный запрос уже поставил этого пользователя в очередь.
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже в листе ожидания")
    db.refresh(entry)
    position = waitlist_positions(db, activity_id).get(entry.id, -1)
    return {"status": "в листе ожидания", "position": position}


@router.delete("/activities/{activity_id}/waitlist/me", status_code=status.HTTP_204_NO_CONTENT)
def leave_waitlist(activity_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    entry = db.scalar(select(WaitlistEntry).where(
        WaitlistEntry.activity_id == activity_id, WaitlistEntry.user_id == user.id
    ))
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вы не в очереди")
    db.delete(entry)
    db.commit()


# ── Отмена (освобождает место → промоут из очереди) ─────────────────────

@router.delete("/activities/{activity_id}/registrations/me", status_code=status.HTTP_204_NO_CONTENT)
def cancel_registration(activity_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Отмена своей записи. Освободившееся место сразу отдаётся первому из листа ожидания."""
    reg = db.scalar(select(Registration).where(
        Registration.activity_id == activity_id,
        Registration.user_id == user.id,
        Registration.status == "active",
    ))
    if reg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активная запись не найдена")

    reg.status = "cancelled"
    db.commit()

    # авто-промоушен: первый подходящий из очереди (без пересечений)
    promote_from_waitlist(db, activity_id)


# ── QR-вход (организатор отмечает присутствие) ──────────────────────────

def _my_registration(db: Session, activity_id: int, user_id: int) -> Registration:
    reg = db.scalar(select(Registration).where(
        Registration.activity_id == activity_id,
        Registration.user_id == user_id,
        Registration.status == "active",
    ))
    if reg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Нет активной записи")
    return reg


@router.get("/activities/{activity_id}/registrations/me/qr")
def my_qr(activity_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """QR-токен + готовые ссылки на картинку (кнопка «Показать QR»)."""
    from app.core.security import qr_token

    reg = _my_registration(db, activity_id, user.id)
    token = qr_token(reg.id, user.id, activity_id)
    base = f"/api/v1/activities/{activity_id}/registrations/me/qr"
    return {
        "registration_id": reg.id,
        "token": token,
        "png_url": f"{base}.png",
        "svg_url": f"{base}.svg",
    }


@router.get("/activities/{activity_id}/registrations/me/qr.png", include_in_schema=False)
def my_qr_png(
    request: Request,
    activity_id: int,
    scale: int = 8,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QR участника обычной картинкой PNG — можно показывать и сохранять."""
    from fastapi.responses import Response

    from app.core.security import qr_token
    from app.services.qr_service import qr_png

    reg = _my_registration(db, activity_id, user.id)
    act = db.get(Activity, activity_id)
    payload = qr_token(reg.id, user.id, activity_id)
    if act is not None:
        payload = f"{payload}?event={act.event_id}"
    png = qr_png(short_link(request, payload), scale=scale)
    return Response(
        png,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="eventflow-qr-{reg.id}.png"'},
    )


@router.get("/activities/{activity_id}/registrations/me/qr.svg", include_in_schema=False)
def my_qr_svg(
    request: Request,
    activity_id: int,
    scale: int = 6,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QR участника в SVG: чёткий на любом экране, легко вставить в страницу."""
    from fastapi.responses import Response

    from app.core.security import qr_token
    from app.services.qr_service import qr_svg

    reg = _my_registration(db, activity_id, user.id)
    act = db.get(Activity, activity_id)
    payload = qr_token(reg.id, user.id, activity_id)
    if act is not None:
        payload = f"{payload}?event={act.event_id}"
    svg = qr_svg(short_link(request, payload), scale=scale)
    return Response(svg, media_type="image/svg+xml")


PROFILE_QR_PREFIX = "eventflow:"


def _extract_scan_payload(token: str) -> str:
    """Из ссылки из QR (.../#/c/EF-XXXXXX) достать сам код."""
    raw = (token or "").strip()
    if "://" not in raw and "/#/c/" not in raw and not raw.startswith("/c/"):
        return raw
    match = re.search(r"/[cs]/([^/?#]+)", raw, re.IGNORECASE)
    return match.group(1) if match else raw


def _profile_code_from_token(token: str) -> str | None:
    """Достать спец-ID: `eventflow:EF-XXXXXX`, `EF-XXXXXX`, `XXXXXX` или ссылка."""
    raw = (token or "").strip()
    if not raw:
        return None
    upper = raw.upper()
    if upper.startswith(PROFILE_QR_PREFIX.upper()):
        upper = upper[len(PROFILE_QR_PREFIX):].strip()

    match = re.search(r"EF-([A-Z0-9]{4,12})", upper)
    if match:
        return f"EF-{match.group(1)}"
    match = re.search(r"/C/([A-Z0-9]{4,12})", upper)
    if match:
        return f"EF-{match.group(1)}"
    match = re.search(r"[?&](?:CODE|ID)=([A-Z0-9]{4,12})", upper)
    if match:
        return f"EF-{match.group(1)}"

    if re.fullmatch(r"[A-Z0-9]{4,12}", upper):
        return f"EF-{upper}"
    return None


def _scan_result(
    *,
    status_text: str,
    present: bool,
    found: bool,
    target: User | None = None,
    registration_id: int | None = None,
    activity_ids: list[int] | None = None,
) -> dict:
    """Единый ответ для экрана «ЕСТЬ / НЕТ» (фронт показывает крупно)."""
    return {
        "status": status_text,
        "present": present,
        "found": found,
        "registration_id": registration_id,
        "activity_ids": activity_ids or [],
        "user": (
            {
                "id": target.id,
                "public_id": target.public_code or f"ID-{target.id}",
                "full_name": target.full_name or target.username,
                "username": target.username,
                "avatar_url": target.avatar_url,
            }
            if target is not None
            else None
        ),
    }


def _mark_present(reg: Registration) -> None:
    if reg.checked_in_at is None:
        reg.checked_in_at = utc_now()


@router.post("/activities/{activity_id}/check-in")
def check_in(activity_id: int, token: str, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Организатор сканирует QR (телефон) — отмечает присутствие участника.

    Принимает QR-билет активности и QR-визитку профиля (`eventflow:EF-…`).
    Подпись проверяется по данным записи из БД (без кэша в памяти): работает
    после рестарта и на нескольких воркерах.
    """
    from app.core.security import token_registration_id, verify_qr_token
    from app.services.profile_service import find_by_public_code

    _activity_with_role(db, activity_id, user, "checker")
    token = _extract_scan_payload(token)

    code = _profile_code_from_token(token)
    if code is not None:
        target = find_by_public_code(db, code)
        if target is None:
            return _scan_result(status_text="Участник не найден", present=False, found=False)
        reg = db.scalar(select(Registration).where(
            Registration.activity_id == activity_id,
            Registration.user_id == target.id,
            Registration.status == "active",
        ))
        if reg is None:
            return _scan_result(
                status_text="Не записан на эту активность",
                present=False,
                found=True,
                target=target,
            )
        _mark_present(reg)
        db.commit()
        return _scan_result(
            status_text="Присутствие отмечено",
            present=True,
            found=True,
            target=target,
            registration_id=reg.id,
            activity_ids=[activity_id],
        )

    reg_id = token_registration_id(token)
    if reg_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Некорректный QR-токен")
    reg = db.get(Registration, reg_id)
    if reg is None or reg.activity_id != activity_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    if not verify_qr_token(token, reg.id, reg.user_id, activity_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Некорректный QR-токен")
    _mark_present(reg)
    db.commit()
    return _scan_result(
        status_text="Присутствие отмечено",
        present=True,
        found=True,
        target=reg.user,
        registration_id=reg.id,
        activity_ids=[activity_id],
    )


@router.post("/events/{event_id}/check-in")
def event_check_in(
    event_id: int,
    token: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Отметка присутствия на всём мероприятии (без выбора активности).

    Организатору на входе достаточно отсканировать QR-визитку: сервер сам
    найдёт активные записи человека в этом событии. Ответ — «ЕСТЬ / НЕТ».
    """
    from app.core.security import token_registration_id, verify_qr_token
    from app.services.profile_service import find_by_public_code

    event = require_event(db, event_id)
    require_checker(db, event, user)
    token = _extract_scan_payload(token)

    code = _profile_code_from_token(token)
    if code is not None:
        target = find_by_public_code(db, code)
        if target is None:
            return _scan_result(status_text="Участник не найден", present=False, found=False)
        regs = db.scalars(
            select(Registration)
            .join(Activity, Activity.id == Registration.activity_id)
            .where(
                Activity.event_id == event_id,
                Registration.user_id == target.id,
                Registration.status == "active",
            )
        ).all()
        if not regs:
            return _scan_result(
                status_text="Не записан на мероприятие",
                present=False,
                found=True,
                target=target,
            )
        for reg in regs:
            _mark_present(reg)
        db.commit()
        return _scan_result(
            status_text="Присутствие отмечено",
            present=True,
            found=True,
            target=target,
            registration_id=regs[0].id,
            activity_ids=[r.activity_id for r in regs],
        )

    reg_id = token_registration_id(token)
    if reg_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Некорректный QR-токен")
    reg = db.get(Registration, reg_id)
    if reg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    act = db.get(Activity, reg.activity_id)
    if act is None or act.event_id != event_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Запись не найдена")
    if not verify_qr_token(token, reg.id, reg.user_id, act.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Некорректный QR-токен")
    _mark_present(reg)
    db.commit()
    return _scan_result(
        status_text="Присутствие отмечено",
        present=True,
        found=True,
        target=reg.user,
        registration_id=reg.id,
        activity_ids=[act.id],
    )


# ── Список участников (панель организатора) ─────────────────────────────

@router.get("/activities/{activity_id}/registrations", response_model=list[ParticipantPublic])
def activity_participants(activity_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """Кто записан: ID и имя (для организатора)."""
    _activity_with_role(db, activity_id, user, "manager")
    rows = db.execute(
        select(User.id, User.public_code, User.username, User.full_name, Registration.checked_in_at)
        .join(Registration, Registration.user_id == User.id)
        .where(Registration.activity_id == activity_id, Registration.status == "active")
        .order_by(Registration.created_at)
    ).all()
    return [
        {
            "id": r.id,
            "public_id": r.public_code or f"ID-{r.id}",
            "username": r.username,
            "full_name": r.full_name,
            "checked_in": r.checked_in_at is not None,
        }
        for r in rows
    ]


# ── Выгрузка (панель организатора): CSV участников мероприятия ──────────

@router.get("/events/{event_id}/participants.csv")
async def participants_csv(event_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)):
    """CSV-список участников мероприятия — только спец-ID, имя и почта.

    Одна строка на человека (без дублей за несколько активностей и без
    отменённых записей): организатору нужен список людей, а не журнал
    «кто зашёл / кто вышел».
    """
    from app.core.async_utils import in_thread

    return await in_thread(_participants_csv, event_id, user, db)


def _participants_csv(event_id: int, user: User, db: Session):
    import csv, io

    from fastapi.responses import Response

    from app.services.event_service import require_event, require_manager

    event = require_event(db, event_id)
    require_manager(db, event, user)

    rows = db.execute(
        select(
            User.id,
            User.public_code,
            User.full_name,
            User.email,
        )
        .join(Registration, Registration.user_id == User.id)
        .join(Activity, Activity.id == Registration.activity_id)
        .where(Activity.event_id == event_id, Registration.status == "active")
        .distinct()
        .order_by(User.full_name)
    ).all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Спец-ID", "Имя", "Почта"])
    for r in rows:
        w.writerow([r.public_code or f"ID-{r.id}", r.full_name or "", r.email or ""])

    csv_data = "\ufeff" + buf.getvalue().replace("\r\n", "\n")
    filename = f"event-{event_id}-participants.csv"
    return Response(csv_data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
