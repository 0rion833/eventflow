// «Календарь» — месяц мероприятий.
//
// Мероприятие показывается в КАЖДОМ дне своего диапазона: если оно идёт
// 9–12 ноября, оно отмечено 9, 10, 11 и 12-го. Это же поведение проверяет
// dayInRange/countOn в lib/calendar.ts.
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { EventItem } from "../api/types";
import { EventCard } from "../components/EventCard";
import { countOn, dayInRange, filterEvents, localISO, monthGrid } from "../lib/calendar";
import { dayTitle } from "../lib/format";
import { EmptyState, PageHead, Spinner } from "../components/ui";
import { IconChevronRight, IconSearch } from "../components/Icons";

const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

/** Мероприятие попадает в каждый день своего диапазона, а не только в старт. */
function eventOnDay(event: EventItem, iso: string): boolean {
  return dayInRange(event.starts_at, event.ends_at, iso);
}

export function CalendarPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [cursor, setCursor] = useState<Date>(() => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    return d;
  });
  const [selected, setSelected] = useState<string>(() => localISO(new Date()));
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api
      .listEvents({ limit: 200 })
      .then((list) => {
        if (!alive) return;
        setEvents(list);
        // Если в текущем месяце событий нет (например, все в будущем году),
        // сразу открываем ближайший месяц с мероприятиями — иначе календарь
        // выглядит пустым, хотя программа заполнена.
        const now = new Date();
        const hasCurrent = list.some((e) => {
          const start = new Date(e.starts_at);
          const end = new Date(e.ends_at);
          const monthStart = new Date(now.getFullYear(), now.getMonth(), 1);
          const monthEnd = new Date(now.getFullYear(), now.getMonth() + 1, 0, 23, 59, 59);
          return end >= monthStart && start <= monthEnd;
        });
        if (!hasCurrent && list.length > 0) {
          const next = list.find((e) => new Date(e.ends_at) >= now) ?? list[list.length - 1];
          const target = new Date(next.starts_at);
          target.setHours(0, 0, 0, 0);
          setCursor(target);
          setSelected(localISO(target));
        }
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : "Не удалось загрузить календарь"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const grid = useMemo(() => monthGrid(cursor), [cursor]);
  const todaysEvents = useMemo(
    () => events.filter((e) => eventOnDay(e, selected)),
    [events, selected],
  );
  const visible = useMemo(() => filterEvents(todaysEvents, query), [todaysEvents, query]);

  const monthLabel = cursor.toLocaleDateString("ru-RU", { month: "long", year: "numeric" });
  const today = localISO(new Date());

  const move = (step: number) => {
    const d = new Date(cursor);
    d.setDate(1);
    d.setMonth(d.getMonth() + step);
    setCursor(d);
  };

  const goToday = () => {
    const now = new Date();
    now.setHours(0, 0, 0, 0);
    setCursor(now);
    setSelected(localISO(now));
  };

  return (
    <div>
      <PageHead
        eyebrow="Календарь"
        title="Месяц мероприятий"
        lead="Многодневное мероприятие отмечено в каждом дне своего проведения. Выберите день, чтобы увидеть карточки."
        actions={
          <div className="row" style={{ gap: 6 }}>
            <button className="btn btn-ghost btn-sm" onClick={() => move(-1)} aria-label="Предыдущий месяц">
              <IconChevronRight size={15} style={{ transform: "rotate(180deg)" }} />
            </button>
            <button className="btn btn-ghost btn-sm" onClick={goToday}>
              Сегодня
            </button>
            <button className="btn btn-ghost btn-sm" onClick={() => move(1)} aria-label="Следующий месяц">
              <IconChevronRight size={15} />
            </button>
          </div>
        }
      />

      <div className="cal-head">
        <h3 style={{ textTransform: "capitalize" }}>{monthLabel}</h3>
        <div style={{ position: "relative", flex: "1 1 260px", maxWidth: 320 }}>
          <span
            style={{
              position: "absolute",
              left: 13,
              top: "50%",
              transform: "translateY(-50%)",
              color: "var(--text-faint)",
            }}
          >
            <IconSearch size={16} />
          </span>
          <input
            className="input"
            style={{ paddingLeft: 38 }}
            placeholder="Поиск по названию или адресу…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {error ? <div className="error-box" style={{ marginBottom: 16 }}>{error}</div> : null}

      <div className="cal-week">
        {WEEKDAYS.map((w) => (
          <div key={w} className="cal-weekday">
            {w}
          </div>
        ))}
      </div>

      <div className="cal-grid">
        {grid.map((day, index) => {
          if (!day) return <div key={`empty-${index}`} className="cal-cell empty" aria-hidden="true" />;
          const iso = localISO(day);
          const count = countOn(events, iso);
          const isToday = iso === today;
          const isSelected = iso === selected;
          return (
            <button
              key={iso}
              type="button"
              className={`cal-cell${isToday ? " is-today" : ""}${isSelected ? " is-selected" : ""}${
                count ? " has-events" : ""
              }`}
              onClick={() => setSelected(iso)}
              aria-pressed={isSelected}
              aria-label={`${day.getDate()}, событий: ${count}`}
            >
              <span className="cal-num">{day.getDate()}</span>
              {count ? <span className="cal-count">{count}</span> : null}
            </button>
          );
        })}
      </div>

      <section className="section">
        <div className="section-head">
          <div>
            <div className="eyebrow">Выбранный день</div>
            <h2 style={{ marginTop: 6, textTransform: "capitalize" }}>{dayTitle(selected)}</h2>
          </div>
          <span className="badge">{visible.length}</span>
        </div>

        {loading ? (
          <Spinner label="Загружаем календарь…" />
        ) : visible.length === 0 ? (
          <EmptyState
            icon="📅"
            title="В этот день мероприятий нет"
            text="Выберите другую дату или откройте программу целиком."
          />
        ) : (
          <div className="grid grid-auto">
            {visible.map((e) => (
              <EventCard key={e.id} event={e} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
