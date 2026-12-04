"""Импорт расписания из .ics (iCalendar).

Организатор выгружает программу из Google Calendar / Outlook / Яндекс.Календаря
и заливает файл — не нужно вручную заводить десятки активностей.

Парсер намеренно минимальный: VEVENT, SUMMARY, DESCRIPTION, LOCATION, DTSTART,
DTEND и DURATION. Никаких внешних зависимостей.

Время приводится к «настенному» местному: приложение хранит время как ввёл
организатор, поэтому события с суффиксом Z переводятся в локальную зону.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

MAX_EVENTS = 200


def _unfold(text: str) -> list[str]:
    """Развернуть свёрнутые строки iCalendar (продолжение — с пробела/таба)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    for line in lines:
        if line.startswith((" ", "\t")) and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _unescape(value: str) -> str:
    return (
        value.replace("\\N", "\n")
        .replace("\\n", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _local_naive(dt: datetime) -> datetime:
    """Перевести aware-время в местное «настенное» без зоны."""
    return dt.astimezone().replace(tzinfo=None)


def _parse_dt(value: str, params: dict[str, str]) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    tzid = params.get("TZID")

    if raw.endswith("Z"):
        try:
            dt = datetime.strptime(raw, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
        return _local_naive(dt)

    if "T" in raw:
        try:
            dt = datetime.strptime(raw, "%Y%m%dT%H%M%S")
        except ValueError:
            return None
        if tzid:
            try:
                return _local_naive(dt.replace(tzinfo=ZoneInfo(tzid)))
            except Exception:
                return dt
        return dt

    try:
        day = datetime.strptime(raw, "%Y%m%d").date()
    except ValueError:
        return None
    return datetime.combine(day, time(9, 0))


_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?)?$",
    re.IGNORECASE,
)


def _parse_duration(value: str) -> timedelta | None:
    match = _DURATION_RE.match((value or "").strip())
    if match is None:
        return None
    parts = {key: int(val) if val else 0 for key, val in match.groupdict().items()}
    delta = timedelta(days=parts["days"], hours=parts["hours"], minutes=parts["minutes"])
    return delta or None


def parse_ics(text: str) -> list[dict]:
    """Разобрать iCalendar и вернуть события: title, description, location, starts_at, ends_at."""
    events: list[dict] = []
    current: dict | None = None

    for line in _unfold(text or ""):
        stripped = line.strip()
        if stripped == "BEGIN:VEVENT":
            current = {"description": None, "location": None}
            continue
        if stripped == "END:VEVENT":
            if current is not None:
                item = _finish_event(current)
                if item is not None:
                    events.append(item)
                    if len(events) >= MAX_EVENTS:
                        break
            current = None
            continue
        if current is None or ":" not in line:
            continue

        head, _, value = line.partition(":")
        chunks = head.split(";")
        name = chunks[0].upper()
        params: dict[str, str] = {}
        for chunk in chunks[1:]:
            key, _, val = chunk.partition("=")
            if key:
                params[key.upper()] = val

        if name == "SUMMARY":
            current["title"] = _unescape(value).strip()
        elif name == "DESCRIPTION":
            current["description"] = _unescape(value).strip()
        elif name == "LOCATION":
            current["location"] = _unescape(value).strip()
        elif name == "DTSTART":
            current["starts_at"] = _parse_dt(value, params)
        elif name == "DTEND":
            current["ends_at"] = _parse_dt(value, params)
        elif name == "DURATION":
            current["duration"] = _parse_duration(value)

    return events


def _finish_event(raw: dict) -> dict | None:
    title = (raw.get("title") or "").strip()
    starts_at = raw.get("starts_at")
    if not title or starts_at is None:
        return None

    ends_at = raw.get("ends_at")
    if ends_at is None:
        delta = raw.get("duration") or timedelta(hours=1)
        ends_at = starts_at + delta
    if ends_at <= starts_at:
        return None

    return {
        "title": title[:180],
        "description": (raw.get("description") or None),
        "location": (raw.get("location") or None),
        "starts_at": starts_at,
        "ends_at": ends_at,
    }
