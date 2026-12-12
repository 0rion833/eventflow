// Карточка мероприятия в сетке (программа, календарь, главная).
import { Link } from "react-router-dom";
import type { EventItem } from "../api/types";
import { dateRange, dayTitle } from "../lib/format";
import { IconArrowRight, IconCalendar, IconPin, IconUsers } from "./Icons";
import { trackSpotlight } from "./magic";

export function EventCard({ event }: { event: EventItem }) {
  const registered = event.days.reduce((s, d) => s + d.registered_total, 0);
  const capacity = event.days.reduce((s, d) => s + d.capacity_total, 0);
  // «Дней программы» — только те, где реально есть активности.
  // Диапазон дат события может быть шире (подготовка, заезд, запас).
  const programDays = event.days.filter((d) => d.activity_count > 0).length || event.days_count;
  const percent = capacity > 0 ? Math.min(100, Math.round((registered / capacity) * 100)) : 0;

  const start = new Date(event.starts_at);
  const day = Number.isNaN(start.getTime()) ? "—" : start.getDate();
  const month = Number.isNaN(start.getTime())
    ? ""
    : start.toLocaleDateString("ru-RU", { month: "short" }).replace(".", "");
  const tone = ((Math.abs(event.id) - 1) % 5) + 1;

  return (
    <Link
      to={`/event/${event.id}`}
      className="card card-hover event-card magic-card"
      onPointerMove={trackSpotlight}
    >
      <span className="card-spot" aria-hidden="true" />
      <div className={`event-card-cover tone-${tone}`}>
        <span className="event-card-kicker">EventFlow · афиша</span>
        <span className="event-card-date">
          <b>{day}</b>
          <span>{month}</span>
        </span>
      </div>
      <span className="event-card-notch left" aria-hidden="true" />
      <span className="event-card-notch right" aria-hidden="true" />

      <div className="event-card-body">
        <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
          <span className="badge badge-accent">
            <IconCalendar size={12} /> {dateRange(event.starts_at, event.ends_at)}
          </span>
          {event.scale_name ? <span className={`badge scale-badge scale-${event.scale || "small"}`}>{event.scale_name}</span> : null}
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

        {capacity > 0 ? (
          <div className="stack-sm" style={{ gap: 5, marginTop: 2 }}>
            <div className="row between">
              <span className="tiny faint">заполнено {percent}%</span>
              <span className="tiny faint mono">{registered}/{capacity}</span>
            </div>
            <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
              <div className={`progress-bar${percent >= 90 ? " warn" : ""}`} style={{ width: `${percent}%` }} />
            </div>
          </div>
        ) : null}

        <div className="event-card-foot">
          <span className="tiny faint">
            {event.days[0] ? dayTitle(event.days[0].date) : "Даты уточняются"}
          </span>
          <span className="map-link">
            Открыть <IconArrowRight size={14} />
          </span>
        </div>
      </div>
    </Link>
  );
}
