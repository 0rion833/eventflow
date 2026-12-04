// Быстрая проверка по ссылке из QR: код уже подставлен, остаётся увидеть ЕСТЬ/НЕТ.
import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem } from "../api/types";
import { useToast } from "../state/ToastContext";
import { EmptyState, PageHead, Spinner } from "../components/ui";
import { QuickCheckIn } from "../components/QuickCheckIn";

export function ShortCheckPage() {
  const { code = "" } = useParams();
  const [params] = useSearchParams();
  const preferred = Number(params.get("event")) || null;
  const toast = useToast();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [eventId, setEventId] = useState<number | null>(preferred);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    api
      .myEvents({ limit: 200 })
      .then((list) => {
        if (!alive) return;
        setEvents(list);
        const preferredExists = preferred !== null && list.some((e) => e.id === preferred);
        setEventId(preferredExists ? preferred : list[0]?.id ?? null);
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : "Не удалось загрузить мероприятия"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [preferred]);

  if (loading) return <Spinner label="Проверяем код…" />;

  if (events.length === 0) {
    return (
      <EmptyState
        icon="🎪"
        title="Нет мероприятий для проверки"
        text="Ссылка работает для организатора или помощника события."
        action={
          <Link to="/admin" className="btn btn-primary">
            В панель организатора
          </Link>
        }
      />
    );
  }

  return (
    <div>
      <PageHead
        eyebrow="Быстрая проверка"
        title="ЕСТЬ или НЕТ"
        lead="Код из QR уже подставлен. Выберите мероприятие, если их несколько."
      />

      {events.length > 1 ? (
        <div className="panel" style={{ marginBottom: 16 }}>
          <label className="label" htmlFor="short-check-event">
            Мероприятие
          </label>
          <select
            id="short-check-event"
            className="select"
            value={eventId ?? ""}
            onChange={(e) => setEventId(Number(e.target.value))}
          >
            {events.map((e) => (
              <option key={e.id} value={e.id}>
                {e.title}
              </option>
            ))}
          </select>
        </div>
      ) : (
        <div className="muted small" style={{ marginBottom: 14 }}>
          {events[0].title}
        </div>
      )}

      {eventId ? <QuickCheckIn key={eventId} eventId={eventId} initialToken={code} /> : null}
    </div>
  );
}
