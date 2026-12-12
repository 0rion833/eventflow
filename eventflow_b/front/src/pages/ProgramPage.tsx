// «Программа» — список опубликованных мероприятий с поиском.
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { SCALE_LIMITS, type EventItem, type EventScale } from "../api/types";
import { EventCard } from "../components/EventCard";
import { NearbyPanel } from "../components/NearbyPanel";
import { IconSearch } from "../components/Icons";
import { useAuth } from "../state/AuthContext";
import { EmptyState, LoadingCards, PageHead } from "../components/ui";

type Filter = "upcoming" | "past" | "all";

export function ProgramPage() {
  const { isAdmin } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [scale, setScale] = useState<EventScale | "all">("all");

  useEffect(() => {
    let alive = true;
    api
      .listEvents({ limit: 100 })
      .then((list) => alive && setEvents(list))
      .catch((e) => alive && setError(e instanceof Error ? e.message : "Не удалось загрузить программу"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const now = Date.now();

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return events.filter((e) => {
      const end = new Date(e.ends_at).getTime();
      const start = new Date(e.starts_at).getTime();
      if (filter === "upcoming" && end < now) return false;
      if (filter === "past" && (end >= now || start > now)) return false;
      if (scale !== "all" && e.scale !== scale) return false;
      if (!q) return true;
      return (
        e.title.toLowerCase().includes(q) ||
        (e.address || "").toLowerCase().includes(q) ||
        (e.description || "").toLowerCase().includes(q)
      );
    });
  }, [events, search, filter, scale, now]);

  const groups = useMemo(() => {
    const map = new Map<string, EventItem[]>();
    for (const e of filtered) {
      const key = e.starts_at.slice(0, 7);
      map.set(key, [...(map.get(key) || []), e]);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [filtered]);

  return (
    <div>
      <PageHead
        eyebrow="Программа"
        title="Мероприятия"
        lead="Конференции, олимпиады и хакатоны."
      />

      <NearbyPanel />

      <div className="row" style={{ marginBottom: 22, gap: 10, flexWrap: "wrap" }}>
        <div style={{ position: "relative", flex: "1 1 320px", maxWidth: 420 }}>
          <span style={{ position: "absolute", left: 13, top: "50%", transform: "translateY(-50%)", color: "var(--text-faint)" }}>
            <IconSearch size={17} />
          </span>
          <input
            className="input"
            style={{ paddingLeft: 40 }}
            placeholder="Поиск: название или адрес…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="row" style={{ gap: 6 }}>
          {(
            [
              ["all", "Все"],
              ["upcoming", "Предстоящие"],
              ["past", "Прошедшие"],
            ] as [Filter, string][]
          ).map(([value, label]) => (
            <button
              key={value}
              className={`chip${filter === value ? " active" : ""}`}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <select
          className="select"
          style={{ maxWidth: 220 }}
          value={scale}
          onChange={(e) => setScale(e.target.value as EventScale | "all")}
          aria-label="Масштаб мероприятия"
        >
          <option value="all">Любой масштаб</option>
          <option value="small">Маленькие · до {SCALE_LIMITS.small}</option>
          <option value="large">Большие · до {SCALE_LIMITS.large}</option>
          <option value="huge">Гигантские · до {SCALE_LIMITS.huge.toLocaleString("ru-RU")}</option>
        </select>
        <div className="grow" />
        <div className="muted small">
          {filtered.length} из {events.length}
        </div>
      </div>

      {error ? <div className="error-box" style={{ marginBottom: 18 }}>{error}</div> : null}

      {loading ? (
        <LoadingCards count={6} />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon="🔍"
          title="Ничего не нашлось"
          text={
            events.length === 0
              ? isAdmin
                ? "Пока нет мероприятий. Создайте событие в панели организатора."
                : "Пока нет мероприятий. Загляните позже."
              : "Измените запрос или фильтр."
          }
          action={
            <div className="row" style={{ justifyContent: "center", flexWrap: "wrap" }}>
              {events.length > 0 && (filter !== "all" || search.trim() || scale !== "all") ? (
                <button
                  className="btn btn-primary"
                  onClick={() => { setFilter("all"); setSearch(""); setScale("all"); }}
                >
                  Показать все мероприятия
                </button>
              ) : null}
              {isAdmin ? (
                <Link to="/admin" className="btn btn-ghost">
                  Панель организатора
                </Link>
              ) : null}
            </div>
          }
        />
      ) : (
        <div className="stack" style={{ gap: 28 }}>
          {groups.map(([month, list]) => (
            <section key={month}>
              <div className="row" style={{ marginBottom: 12, gap: 10 }}>
                <h3 style={{ textTransform: "capitalize" }}>
                  {new Date(`${month}-01T00:00:00`).toLocaleDateString("ru-RU", {
                    month: "long",
                    year: "numeric",
                  })}
                </h3>
                <span className="badge">{list.length}</span>
              </div>
              <div className="grid grid-auto">
                {list.map((e) => (
                  <EventTile key={e.id} event={e} />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

function EventTile({ event }: { event: EventItem }) {
  return <EventCard event={event} />;
}

