// «Моя программа» — мероприятия, где участвует пользователь.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { MyScheduleEntry } from "../api/types";
import { dateRange } from "../lib/format";
import { EmptyState, PageHead, Spinner } from "../components/ui";

interface EventGroup {
  eventId: number;
  title: string;
  startsAt: string;
  endsAt: string;
  activities: number;
  visited: number;
}

export function MySchedulePage() {
  const [entries, setEntries] = useState<MyScheduleEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const aliveRef = useRef(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.mySchedule();
      if (!aliveRef.current) return;
      setEntries(list);
      setError("");
    } catch (e) {
      if (!aliveRef.current) return;
      setError(e instanceof Error ? e.message : "Не удалось загрузить программу");
    } finally {
      if (aliveRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    aliveRef.current = true;
    void load();
    return () => {
      aliveRef.current = false;
    };
  }, [load]);

  const events = useMemo(() => {
    const map = new Map<number, EventGroup>();
    for (const entry of entries) {
      const current = map.get(entry.event_id);
      if (!current) {
        map.set(entry.event_id, {
          eventId: entry.event_id,
          title: entry.event_title,
          startsAt: entry.activity.starts_at,
          endsAt: entry.activity.ends_at,
          activities: 1,
          visited: entry.checked_in ? 1 : 0,
        });
        continue;
      }
      if (entry.activity.starts_at < current.startsAt) current.startsAt = entry.activity.starts_at;
      if (entry.activity.ends_at > current.endsAt) current.endsAt = entry.activity.ends_at;
      current.activities += 1;
      if (entry.checked_in) current.visited += 1;
    }
    return [...map.values()].sort((a, b) => a.startsAt.localeCompare(b.startsAt));
  }, [entries]);

  return (
    <div>
      <PageHead
        eyebrow="Личный кабинет"
        title="Моя программа"
        lead="Мероприятия, на которые вы записаны."
      />

      {error ? <div className="error-box" style={{ marginBottom: 18 }}>{error}</div> : null}

      {loading ? (
        <Spinner label="Загружаем программу…" />
      ) : events.length === 0 ? (
        <EmptyState
          icon="🎟"
          title="Пока пусто"
          text="Запишитесь на мероприятие — оно появится здесь."
          action={
            <Link to="/program" className="btn btn-primary">
              К программе
            </Link>
          }
        />
      ) : (
        <div className="stack-sm">
          {events.map((event) => (
            <div key={event.eventId} className="panel">
              <div className="row between" style={{ gap: 16 }}>
                <div style={{ minWidth: 0 }}>
                  <div className="strong">{event.title}</div>
                  <div className="muted small" style={{ marginTop: 4 }}>
                    {dateRange(event.startsAt, event.endsAt)} · {event.activities} активностей
                    {event.visited ? ` · посещено ${event.visited}` : ""}
                  </div>
                </div>
                <Link to={`/event/${event.eventId}`} className="btn btn-primary btn-sm">
                  Открыть
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
