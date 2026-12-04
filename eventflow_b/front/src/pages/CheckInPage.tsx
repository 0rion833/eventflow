// QR-вход: организатор выбирает мероприятие, наводит камеру на QR участника
// и видит крупное «ЕСТЬ / НЕТ». Списки участников для этого не нужны.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem } from "../api/types";
import { useToast } from "../state/ToastContext";
import { EmptyState, PageHead, Spinner } from "../components/ui";
import { QuickCheckIn } from "../components/QuickCheckIn";
import { IconCalendar, IconQr } from "../components/Icons";
import { dateRange } from "../lib/format";

export function CheckInPage() {
  const toast = useToast();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [eventId, setEventId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    api
      .myEvents({ limit: 200 })
      .then((list) => {
        if (!aliveRef.current) return;
        setEvents(list);
        if (list[0]) setEventId(list[0].id);
      })
      .catch((e) => {
        if (aliveRef.current) toast.error(e instanceof Error ? e.message : "Не удалось загрузить мероприятия");
      })
      .finally(() => {
        if (aliveRef.current) setLoading(false);
      });
    return () => {
      aliveRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading) return <Spinner label="Загружаем мероприятия…" />;

  if (events.length === 0) {
    return (
      <EmptyState
        icon="🎪"
        title="Нет мероприятий для отметки"
        text="QR-вход доступен организатору мероприятия с программой."
        action={
          <Link to="/admin" className="btn btn-primary">
            В панель организатора
          </Link>
        }
      />
    );
  }

  const selected = events.find((e) => e.id === eventId) || null;

  return (
    <div>
      <PageHead
        eyebrow="QR-вход"
        title="Есть или нет"
        lead="Введите код с QR-билета или визитки профиля. Ответ появится крупно: ЕСТЬ — присутствие отмечено, НЕТ — человека нет в списке."
        actions={
          <Link to="/admin" className="btn btn-ghost">
            <IconCalendar size={16} /> Мои мероприятия
          </Link>
        }
      />

      <div className="checkin-layout">
        <div className="panel">
          <h3 style={{ marginBottom: 14 }}>Мероприятие</h3>
          <select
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

          {selected ? (
            <div className="checkin-event-meta">
              <span className="badge">
                <IconCalendar size={12} /> {dateRange(selected.starts_at, selected.ends_at)}
              </span>
              <span className={`badge scale-badge scale-${selected.scale || "small"}`}>
                {selected.scale_name || "Маленькое"} · до {selected.capacity_limit ?? 120}
              </span>
            </div>
          ) : null}

          <div className="hint" style={{ marginTop: 14 }}>
            Код можно ввести вручную: <span className="mono">EF-XXXXXX</span> или просто{" "}
            <span className="mono">XXXXXX</span>. QR также открывается обычной камерой телефона.
          </div>
        </div>

        <div className="panel">
          <div className="row-tight" style={{ marginBottom: 10 }}>
            <IconQr size={17} />
            <span className="strong">Проверка кода</span>
          </div>
          {eventId ? (
            <QuickCheckIn eventId={eventId} />
          ) : (
            <div className="muted small">Сначала выберите мероприятие.</div>
          )}
        </div>
      </div>
    </div>
  );
}
