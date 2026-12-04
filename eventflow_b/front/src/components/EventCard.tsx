// Карточка мероприятия в сетке (программа, календарь, главная).
import { Link } from "react-router-dom";
import type { EventItem } from "../api/types";
import { dateRange, dayTitle } from "../lib/format";
import { IconArrowRight, IconCalendar, IconPin, IconUsers } from "./Icons";

export function EventCard({ event }: { event: EventItem }) {
  const registered = event.days.reduce((s, d) => s + d.registered_total, 0);
  // «Дней программы» — только те, где реально есть активности.
  // Диапазон дат события может быть шире (подготовка, заезд, запас).
  const programDays = event.days.filter((d) => d.activity_count > 0).length || event.days_count;

  return (
    <Link to={`/event/${event.id}`} className="card card-hover event-card">
      <div className="event-card-cover" />
      <div className="row" style={{ gap: 8 }}>
        <span className="badge badge-accent">
          <IconCalendar size={12} /> {dateRange(event.starts_at, event.ends_at)}
        </span>
        {event.is_private ? <span className="badge badge-warn">по приглашению</span> : null}
      </div>

      <div className="event-card-title">{event.title}</div>
      {event.description ? <div className="muted small clamp-2">{event.description}</div> : null}

      <div className="event-meta">
        <IconPin size={15} /> {event.address || "Адрес уточняется"}
      </div>
      <div className="event-meta">
        <IconUsers size={15} /> {registered} участников ·{" "}
        {programDays === 1 ? "1 день программы" : `${programDays} дн. программы`}
      </div>

      <div className="row between" style={{ marginTop: "auto", paddingTop: 6 }}>
        <span className="tiny faint">
          {event.days[0] ? dayTitle(event.days[0].date) : "Даты уточняются"}
        </span>
        <span className="map-link">
          Открыть <IconArrowRight size={14} />
        </span>
      </div>
    </Link>
  );
}
