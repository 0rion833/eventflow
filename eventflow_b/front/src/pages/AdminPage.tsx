// Панель организатора: свои мероприятия и создание нового события.
import type { FormEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem, EventScale } from "../api/types";
import { SCALE_LIMITS, SCALE_NAMES } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { dateRange, fromInputValue, peopleLabel, percentLabel } from "../lib/format";
import { EmptyState, Field, LoadingCards, Modal, PageHead, Stat } from "../components/ui";
import { IconCalendar, IconPlus, IconChart, IconQr, IconArrowRight, IconDownload } from "../components/Icons";

export function AdminPage() {
  const toast = useToast();
  const { isAdmin } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const aliveRef = useRef(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.myEvents({ limit: 200 });
      if (!aliveRef.current) return;
      setEvents(list);
      setError("");
    } catch (e) {
      if (!aliveRef.current) return;
      setError(e instanceof Error ? e.message : "Не удалось загрузить мероприятия");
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

  const totalRegistered = events.reduce(
    (s, e) => s + e.days.reduce((x, d) => x + d.registered_total, 0),
    0,
  );
  const totalCapacity = events.reduce(
    (s, e) => s + e.days.reduce((x, d) => x + d.capacity_total, 0),
    0,
  );
  const totalActivities = events.reduce(
    (s, e) => s + e.days.reduce((x, d) => x + d.activity_count, 0),
    0,
  );

  return (
    <div>
      <PageHead
        eyebrow="Организатору"
        title="Мои мероприятия"
        lead={
          isAdmin
            ? "Создайте мероприятие и добавьте активности — участники увидят его в программе после публикации."
            : "Мероприятия, где вы организатор или менеджер."
        }
        actions={
          <>
            <Link to="/check-in" className="btn btn-ghost">
              <IconQr size={16} /> QR-вход
            </Link>
            {isAdmin ? (
              <button className="btn btn-primary" onClick={() => setCreating(true)}>
                <IconPlus size={16} /> Новое мероприятие
              </button>
            ) : null}
          </>
        }
      />

      <div className="grid grid-4" style={{ marginBottom: 24 }}>
        <Stat value={events.length} label="мероприятий" />
        <Stat value={totalActivities} label="активностей" />
        <Stat value={totalRegistered} label="записей участников" />
        <Stat
          value={percentLabel(totalCapacity ? (totalRegistered / totalCapacity) * 100 : 0)}
          label="средняя заполняемость"
        />
      </div>

      {error ? <div className="error-box" style={{ marginBottom: 18 }}>{error}</div> : null}

      {loading ? (
        <LoadingCards count={3} />
      ) : events.length === 0 ? (
        <EmptyState
          icon="🎪"
          title="Мероприятий пока нет"
          text={
            isAdmin
              ? "Создайте первое событие: название, даты и адрес. Дальше — план дня и активности."
              : "Здесь появятся мероприятия, где вы организатор или менеджер."
          }
          action={
            isAdmin ? (
              <button className="btn btn-primary" onClick={() => setCreating(true)}>
                <IconPlus size={16} /> Создать мероприятие
              </button>
            ) : undefined
          }
        />
      ) : (
        <div className="stack-sm">
          {events.map((e) => (
            <EventRow key={e.id} event={e} onChanged={load} />
          ))}
        </div>
      )}

      {creating ? (
        <CreateEventModal
          onClose={() => setCreating(false)}
          onCreated={async () => {
            setCreating(false);
            await load();
            toast.success("Мероприятие создано. Добавьте активности.");
          }}
        />
      ) : null}
    </div>
  );
}

function EventRow({ event, onChanged }: { event: EventItem; onChanged: () => Promise<void> }) {
  const toast = useToast();
  const registered = event.days.reduce((s, d) => s + d.registered_total, 0);
  const capacity = event.days.reduce((s, d) => s + d.capacity_total, 0);
  const activities = event.days.reduce((s, d) => s + d.activity_count, 0);
  const percent = capacity ? (registered / capacity) * 100 : 0;
  const canPublish = event.my_role === "owner";
  const canManage = canPublish || event.my_role === "manager";

  const togglePublish = async () => {
    try {
      await api.updateEvent(event.id, { is_published: !event.is_published });
      toast.success(event.is_published ? "Снято с публикации" : "Опубликовано в программе");
      await onChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось изменить публикацию");
    }
  };

  return (
    <div className="card" style={{ padding: 18 }}>
      <div className="row between admin-event-row" style={{ alignItems: "flex-start", gap: 16 }}>
        <div style={{ minWidth: 0 }}>
          <div className="row admin-event-badges" style={{ gap: 8, marginBottom: 6 }}>
            <span className="badge badge-accent">
              <IconCalendar size={11} /> {dateRange(event.starts_at, event.ends_at)}
            </span>
            {event.is_published ? (
              <span className="badge badge-ok">опубликовано</span>
            ) : (
              <span className="badge badge-warn">черновик</span>
            )}
            {event.is_private ? <span className="badge">по приглашению</span> : null}
            <span className={`badge scale-badge scale-${event.scale || "small"}`}>
              {event.scale_name || "Маленькое"} · до {event.capacity_limit ?? 120}
            </span>
          </div>
          <h3 style={{ fontSize: 17 }}>{event.title}</h3>
          <div className="muted small" style={{ marginTop: 4 }}>
            {event.address || "Адрес не указан"} · {activities} активностей · {peopleLabel(registered)}
            {" · "}
            {percentLabel(percent)} заполнено
          </div>
        </div>

        <div className="row admin-event-actions" style={{ gap: 6 }}>
          {canPublish ? (
            <button className="btn btn-ghost btn-sm" onClick={() => void togglePublish()}>
              {event.is_published ? "Снять" : "Опубликовать"}
            </button>
          ) : null}
          {canManage ? (
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => {
                void api.downloadParticipantsCsv(event.id).catch((err) => {
                  toast.error(err instanceof Error ? err.message : "Не удалось выгрузить участников");
                });
              }}
              title="Участники CSV"
            >
              <IconDownload size={14} />
            </button>
          ) : null}
          <Link to={`/event/${event.id}`} className="btn btn-primary btn-sm">
            Управлять <IconArrowRight size={14} />
          </Link>
        </div>
      </div>

      <div className="progress" style={{ marginTop: 12 }}>
        <div className="progress-bar" style={{ width: `${Math.min(100, percent)}%` }} />
      </div>
    </div>
  );
}

function CreateEventModal({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: () => Promise<void>;
}) {
  const toast = useToast();
  const { user } = useAuth();
  const toLocalInput = (date: Date) => {
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  };
  const minStartDate = new Date(Date.now() + 60_000);
  minStartDate.setSeconds(0, 0);
  const defaultStart = new Date(minStartDate.getTime() + 60 * 60 * 1000);
  const defaultEnd = new Date(defaultStart.getTime() + 8 * 60 * 60 * 1000);
  const minStartAt = toLocalInput(minStartDate);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [address, setAddress] = useState("");
  const [startsAt, setStartsAt] = useState(() => toLocalInput(defaultStart));
  const [endsAt, setEndsAt] = useState(() => toLocalInput(defaultEnd));
  const [published, setPublished] = useState(true);
  const [scale, setScale] = useState<EventScale>("small");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (new Date(startsAt).getTime() < Date.now()) {
      toast.error("Начало мероприятия должно быть в будущем.");
      return;
    }
    if (new Date(endsAt).getTime() <= new Date(startsAt).getTime()) {
      toast.error("Окончание должно быть позже начала.");
      return;
    }
    setBusy(true);
    try {
      await api.createEvent({
        title: title.trim(),
        description: description.trim() || null,
        address: address.trim() || null,
        starts_at: fromInputValue(startsAt),
        ends_at: fromInputValue(endsAt),
        is_published: published,
        is_private: false,
        scale,
      });
      await onCreated();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось создать мероприятие");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Новое мероприятие" onClose={onClose} size="lg">
      <form onSubmit={submit}>
        <Field label="Название">
          <input
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Хакатон EventFlow 2026"
            minLength={3}
            maxLength={180}
            required
          />
        </Field>
        <Field label="Описание">
          <textarea
            className="textarea"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Коротко о программе и для кого мероприятие"
          />
        </Field>
        <Field label="Адрес" hint="По адресу построится ссылка «Показать на карте»">
          <input
            className="input"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Москва, ул. Тверская, 7"
            maxLength={255}
          />
        </Field>
        <Field
          label="Масштаб мероприятия"
          hint="Лимит участников задаёт сервер: маленькое — 120, большое — 500, гигантское — 10 000 (нужен «Организатор+»)"
        >
          <select className="select" value={scale} onChange={(e) => setScale(e.target.value as EventScale)}>
            {(Object.keys(SCALE_LIMITS) as EventScale[]).map((key) => (
              <option key={key} value={key} disabled={key === "huge" && !user?.organizer_plus}>
                {SCALE_NAMES[key]} (до {SCALE_LIMITS[key]})
                {key === "huge" && !user?.organizer_plus ? " — нужен Организатор+" : ""}
              </option>
            ))}
          </select>
        </Field>
        <div className="field-row">
          <Field label="Начало">
            <input
              className="input"
              type="datetime-local"
              value={startsAt}
              min={minStartAt}
              onChange={(e) => {
                const next = e.target.value;
                setStartsAt(next);
                setEndsAt((current) => current <= next
                  ? toLocalInput(new Date(new Date(next).getTime() + 60 * 60 * 1000))
                  : current);
              }}
              required
            />
          </Field>
          <Field label="Окончание">
            <input
              className="input"
              type="datetime-local"
              value={endsAt}
              min={toLocalInput(new Date(new Date(startsAt).getTime() + 60_000))}
              onChange={(e) => setEndsAt(e.target.value)}
              required
            />
          </Field>
        </div>
        <label className="checkbox" style={{ marginBottom: 16 }}>
          <input type="checkbox" checked={published} onChange={(e) => setPublished(e.target.checked)} />
          <span>
            Опубликовать сразу
            <span className="tiny faint" style={{ display: "block" }}>
              Событие появится в публичной программе.
            </span>
          </span>
        </label>

        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy || title.trim().length < 3}>
            {busy ? "Создаём…" : "Создать"} <IconChart size={15} />
          </button>
        </div>
      </form>
    </Modal>
  );
}

