// Панель организатора внутри страницы мероприятия:
// залы, план дня, аналитика, участники и настройки события.
import type { FormEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type {
  Activity,
  Block,
  EventAnalytics,
  EventInvite,
  EventItem,
  EventLocations,
  EventScale,
  EventStaffMember,
  Participant,
  Room,
} from "../api/types";
import { SCALE_LIMITS, SCALE_NAMES } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { EventMap } from "../components/EventMap";
import {
  BLOCK_KIND_LABELS,
  LOCKED_BLOCK_KINDS,
  VENUE_TYPES,
  blockKindLabel,
  dateRange,
  dayTitle,
  durationLabel,
  fromInputValue,
  isoDate,
  timeOf,
  toInputValue,
  venueLabel,
  venueLimit,
} from "../lib/format";
import { EmptyState, Field, LoadingCards, Modal, Spinner, Stat } from "../components/ui";
import {
  IconDownload,
  IconEdit,
  IconLayers,
  IconLink,
  IconPlus,
  IconSpark,
  IconTrash,
  IconUpload,
  IconUsers,
} from "../components/Icons";

type Tab = "rooms" | "plan" | "analytics" | "participants" | "staff" | "settings";

interface Props {
  tab: Tab | "program";
  event: EventItem;
  rooms: Room[];
  onRoomsChanged: () => Promise<void>;
  onEventChanged: () => Promise<void>;
  onScheduleChanged: () => void;
}

export function EventManage(props: Props) {
  switch (props.tab) {
    case "rooms":
      return <RoomsTab {...props} />;
    case "plan":
      return <PlanTab {...props} />;
    case "analytics":
      return <AnalyticsTab {...props} />;
    case "participants":
      return <ParticipantsTab {...props} />;
    case "staff":
      return <StaffTab {...props} />;
    case "settings":
      return <SettingsTab {...props} />;
    default:
      return null;
  }
}

/* ── Команда события ───────────────────────────────────────────────────── */

const STAFF_ROLES = [
  { value: "manager", label: "Менеджер", hint: "Программа, залы, план дня и аналитика" },
  { value: "checker", label: "Проверяющий", hint: "Только отметка входа по QR" },
];

function StaffTab({ event }: Props) {
  const toast = useToast();
  const [rows, setRows] = useState<EventStaffMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("checker");
  const [busy, setBusy] = useState(false);
  const aliveRef = useRef(true);

  const load = async () => {
    setLoading(true);
    try {
      const list = await api.staff(event.id);
      if (aliveRef.current) setRows(list);
    } catch (err) {
      if (aliveRef.current) toast.error(err instanceof Error ? err.message : "Не удалось загрузить команду");
    } finally {
      if (aliveRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    aliveRef.current = true;
    void load();
    return () => {
      aliveRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [event.id]);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    setBusy(true);
    try {
      await api.addStaff(event.id, { email: email.trim(), role });
      setEmail("");
      toast.success("Помощник добавлен");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось добавить помощника");
    } finally {
      setBusy(false);
    }
  };

  const changeRole = async (row: EventStaffMember, next: string) => {
    try {
      await api.updateStaff(event.id, row.user_id, next);
      toast.success("Роль обновлена");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось сменить роль");
    }
  };

  const remove = async (row: EventStaffMember) => {
    if (!window.confirm(`Убрать ${row.full_name} из команды?`)) return;
    try {
      await api.removeStaff(event.id, row.user_id);
      toast.success("Помощник удалён");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось удалить помощника");
    }
  };

  const selected = STAFF_ROLES.find((r) => r.value === role);

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.6fr) minmax(280px, 1fr)", alignItems: "start" }}>
      <div className="panel">
        <div className="row between" style={{ marginBottom: 14 }}>
          <div>
            <h3>Команда мероприятия</h3>
            <div className="muted small" style={{ marginTop: 4 }}>
              Помощники видят событие в «Моих» — со своей ролью и правами.
            </div>
          </div>
          <span className="badge">{rows.length}</span>
        </div>

        {loading ? (
          <Spinner label="Загружаем команду…" />
        ) : rows.length === 0 ? (
          <EmptyState
            icon="🛡️"
            title="Помощников пока нет"
            text="Добавьте менеджера для программы или проверяющего на входе."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Человек</th>
                  <th>E-mail</th>
                  <th>Роль</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.user_id}>
                    <td className="strong">{row.full_name}</td>
                    <td className="muted small">{row.email}</td>
                    <td>
                      <select
                        className="select"
                        value={row.role}
                        onChange={(e) => void changeRole(row, e.target.value)}
                      >
                        {STAFF_ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                        <button className="btn btn-danger btn-sm" onClick={() => void remove(row)}>
                          <IconTrash size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <form className="panel" onSubmit={add}>
        <h3 style={{ marginBottom: 14 }}>Добавить помощника</h3>
        <Field label="E-mail" hint="Человек должен быть зарегистрирован на платформе">
          <input
            className="input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="helper@mail.ru"
            required
          />
        </Field>
        <Field label="Роль" hint={selected?.hint}>
          <select className="select" value={role} onChange={(e) => setRole(e.target.value)}>
            {STAFF_ROLES.map((r) => (
              <option key={r.value} value={r.value}>
                {r.label}
              </option>
            ))}
          </select>
        </Field>
        <button className="btn btn-primary btn-block" disabled={busy || !email.trim()}>
          <IconPlus size={16} /> {busy ? "Добавляем…" : "Добавить в команду"}
        </button>
      </form>
    </div>
  );
}

/* ── Залы ──────────────────────────────────────────────────────────────── */

function RoomsTab({ event, rooms, onRoomsChanged }: Props) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [type, setType] = useState("auditorium");
  const [capacity, setCapacity] = useState<string>("");
  const [floor, setFloor] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<Room | null>(null);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api.createRoom(event.id, {
        name: name.trim(),
        venue_type: type as never,
        floor: floor.trim() || null,
        capacity: capacity ? Number(capacity) : null,
      });
      setName("");
      setCapacity("");
      setFloor("");
      toast.success("Зал добавлен");
      await onRoomsChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось добавить зал");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (room: Room) => {
    if (!window.confirm(`Удалить зал «${room.name}»?`)) return;
    try {
      await api.deleteRoom(event.id, room.id);
      toast.success("Зал удалён");
      await onRoomsChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось удалить зал");
    }
  };

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.6fr) minmax(280px, 1fr)", alignItems: "start" }}>
      <div className="panel">
        <div className="row between" style={{ marginBottom: 14 }}>
          <div>
            <h3>Аудитории</h3>
            <div className="muted small" style={{ marginTop: 4 }}>
              Вместимость ограничена типом площадки — обойти лимит нельзя.
            </div>
          </div>
          <span className="badge">{rooms.length}</span>
        </div>

        {rooms.length === 0 ? (
          <EmptyState
            icon="🚪"
            title="Залов пока нет"
            text="Добавьте первый зал — без него нельзя создать активность с ограничением мест."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Зал</th>
                  <th>Тип</th>
                  <th>Этаж</th>
                  <th>Вместимость</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rooms.map((r) => (
                  <tr key={r.id}>
                    <td className="strong">{r.name}</td>
                    <td className="muted">{venueLabel(r.venue_type)}</td>
                    <td className="muted">{r.floor || "—"}</td>
                    <td className="mono">{r.capacity}</td>
                    <td>
                      <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                        <button className="btn btn-ghost btn-sm" onClick={() => setEditing(r)}>
                          <IconEdit size={14} />
                        </button>
                        <button className="btn btn-danger btn-sm" onClick={() => void remove(r)}>
                          <IconTrash size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <form className="panel" onSubmit={add}>
        <h3 style={{ marginBottom: 14 }}>Новый зал</h3>
        <Field label="Название">
          <input
            className="input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Аудитория 101"
            maxLength={100}
            required
          />
        </Field>
        <Field label="Тип площадки" hint={`Максимум для этого типа — ${venueLimit(type)} мест`}>
          <select className="select" value={type} onChange={(e) => setType(e.target.value)}>
            {VENUE_TYPES.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label} (до {v.limit})
              </option>
            ))}
          </select>
        </Field>
        <Field label="Этаж / крыло" hint="Карта одна — по адресу мероприятия; здесь только ориентир">
          <input
            className="input"
            value={floor}
            onChange={(e) => setFloor(e.target.value)}
            placeholder="1 этаж, левое крыло"
            maxLength={60}
          />
        </Field>
        <Field label="Вместимость" hint="Оставьте пустым — возьмём максимум по типу и масштабу">
          <input
            className="input"
            type="number"
            min={1}
            max={Math.min(venueLimit(type), event.capacity_limit ?? venueLimit(type))}
            value={capacity}
            onChange={(e) => setCapacity(e.target.value)}
            placeholder={String(Math.min(venueLimit(type), event.capacity_limit ?? venueLimit(type)))}
          />
        </Field>
        <button className="btn btn-primary btn-block" disabled={busy || !name.trim()}>
          <IconPlus size={16} /> {busy ? "Добавляем…" : "Добавить зал"}
        </button>
      </form>

      {editing ? (
        <EditRoomModal
          room={editing}
          eventId={event.id}
          onClose={() => setEditing(null)}
          onSaved={async () => {
            setEditing(null);
            await onRoomsChanged();
            toast.success("Зал обновлён");
          }}
        />
      ) : null}
    </div>
  );
}

function EditRoomModal({
  room,
  eventId,
  onClose,
  onSaved,
}: {
  room: Room;
  eventId: number;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const toast = useToast();
  const [name, setName] = useState(room.name);
  const [capacity, setCapacity] = useState(String(room.capacity));
  const [floor, setFloor] = useState(room.floor || "");
  const [busy, setBusy] = useState(false);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.updateRoom(eventId, room.id, {
        name: name !== room.name ? name : undefined,
        capacity: Number(capacity) !== room.capacity ? Number(capacity) : undefined,
        floor: floor !== (room.floor || "") ? floor : undefined,
      });
      await onSaved();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось сохранить зал");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Изменить зал" onClose={onClose}>
      <form onSubmit={save}>
        <Field label="Название">
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} required />
        </Field>
        <Field label="Этаж / крыло">
          <input className="input" value={floor} onChange={(e) => setFloor(e.target.value)} maxLength={60} />
        </Field>
        <Field label="Вместимость" hint={`Не больше ${venueLimit(room.venue_type)} для типа «${venueLabel(room.venue_type)}»`}>
          <input
            className="input"
            type="number"
            min={1}
            max={venueLimit(room.venue_type)}
            value={capacity}
            onChange={(e) => setCapacity(e.target.value)}
          />
        </Field>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Сохраняем…" : "Сохранить"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

/* ── План дня ──────────────────────────────────────────────────────────── */

function PlanTab({ event, onScheduleChanged }: Props) {
  const toast = useToast();
  const [date, setDate] = useState(event.days[0]?.date || isoDate(event.starts_at));
  const [blocks, setBlocks] = useState<Block[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [loading, setLoading] = useState(true);
  const [blockDraft, setBlockDraft] = useState<{ initial?: Block } | null>(null);
  const [activityDraft, setActivityDraft] = useState<{ initial?: Activity } | null>(null);
  const [moving, setMoving] = useState<Activity | null>(null);
  const [copyOpen, setCopyOpen] = useState(false);
  const aliveRef = useRef(true);

  const load = async () => {
    setLoading(true);
    try {
      const [b, a] = await Promise.all([api.blocks(event.id, date), api.activities(event.id)]);
      if (!aliveRef.current) return;
      setBlocks(b);
      setActivities(a.filter((x) => isoDate(x.starts_at) === date));
    } catch (e) {
      if (aliveRef.current) toast.error(e instanceof Error ? e.message : "Не удалось загрузить план дня");
    } finally {
      if (aliveRef.current) setLoading(false);
    }
  };

  useEffect(() => {
    aliveRef.current = true;
    void load();
    return () => {
      aliveRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, event.id]);

  const preset = async () => {
    try {
      await api.applyPreset(event.id, date);
      toast.success("Стандартный день добавлен: 09:00–18:00 с обедом");
      await load();
      onScheduleChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось применить пресет");
    }
  };

  const importFile = async (file: File) => {
    try {
      const text = await file.text();
      const result = await api.importIcs(event.id, text);
      toast.success(`Импортировано активностей: ${result.created}`);
      if (result.skipped.length) {
        const preview = result.skipped
          .slice(0, 2)
          .map((item) => `${item.title} — ${item.reason}`)
          .join("; ");
        const hasDateSkip = result.skipped.some((item) => item.reason.includes("вне дат"));
        toast.push(
          `${hasDateSkip ? "Даты в файле должны попадать в даты мероприятия (" + dateRange(event.starts_at, event.ends_at) + "). " : ""}Пропущено ${result.skipped.length}: ${preview}`,
          "info",
        );
      }
      await load();
      onScheduleChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось прочитать .ics");
    }
  };

  const removeBlock = async (block: Block) => {
    if (!window.confirm(`Удалить блок «${block.title}»?`)) return;
    try {
      await api.deleteBlock(event.id, block.id);
      await load();
      onScheduleChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось удалить блок");
    }
  };

  const removeActivity = async (activity: Activity) => {
    if (
      !window.confirm(
        `Удалить активность «${activity.title}»? Записи участников тоже удалятся.`,
      )
    ) {
      return;
    }
    try {
      await api.deleteActivity(event.id, activity.id);
      toast.success("Активность удалена");
      await load();
      onScheduleChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось удалить активность");
    }
  };

  const toActivity = async (block: Block) => {
    try {
      await api.blockToActivity(event.id, block.id, {});
      toast.success("Блок превращён в активность");
      await load();
      onScheduleChanged();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось создать активность");
    }
  };

  return (
    <div className="stack">
      <div className="panel">
        <div className="row between" style={{ alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div>
            <h3>Расписание</h3>
            <div className="muted small" style={{ marginTop: 4 }}>
              Выберите день и добавьте блок или активность — дата подставится сама.
              Блок — это обед или регистрация, активность — то, куда записываются.
            </div>
          </div>
          <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
            <label className="btn btn-ghost" style={{ cursor: "pointer" }}>
              <IconUpload size={16} /> Импорт .ics
              <input
                type="file"
                accept=".ics,text/calendar"
                style={{ display: "none" }}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void importFile(file);
                }}
              />
            </label>
            <div
              className="muted tiny"
              style={{ flexBasis: "100%", width: "100%" }}
            >
              В файле укажите даты {dateRange(event.starts_at, event.ends_at)} — иначе активности
              будут пропущены как «вне дат мероприятия».
            </div>
            <button
              className="btn btn-ghost"
              onClick={() => setCopyOpen(true)}
              disabled={event.days.length < 2}
              title={event.days.length < 2 ? "Нужен второй день" : "Скопировать программу дня"}
            >
              <IconLayers size={16} /> Копировать день
            </button>
            <button className="btn btn-ghost" onClick={preset} title="Готовый день 09:00–18:00">
              <IconSpark size={16} /> Шаблон
            </button>
            <button className="btn btn-ghost" onClick={() => setBlockDraft({})}>
              <IconPlus size={16} /> Блок
            </button>
            <button className="btn btn-primary" onClick={() => setActivityDraft({})}>
              <IconPlus size={16} /> Активность
            </button>
          </div>
        </div>

        <div className="day-tabs" style={{ marginTop: 16 }}>
          {event.days.map((day) => (
            <button
              key={day.date}
              className={`day-tab${date === day.date ? " active" : ""}`}
              onClick={() => setDate(day.date)}
            >
              {dayTitle(day.date)}
              <small>{day.activity_count} активностей</small>
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <Spinner label="Загружаем план…" />
      ) : (
        <div className="panel">
          <div className="row between" style={{ marginBottom: 12 }}>
            <h3 style={{ fontSize: 16 }}>Программа дня</h3>
            <span className="badge">{blocks.length + activities.length}</span>
          </div>

          {blocks.length + activities.length === 0 ? (
            <div className="muted small">
              На этот день пока пусто. Добавьте блок (обед, регистрация) или активность,
              на которую записываются участники.
            </div>
          ) : (
            <div className="timeline">
              {[
                ...blocks.map((block) => ({ type: "block" as const, block })),
                ...activities.map((activity) => ({ type: "activity" as const, activity })),
              ]
                .sort((left, right) => {
                  const a = left.type === "block" ? left.block.starts_at : left.activity.starts_at;
                  const b = right.type === "block" ? right.block.starts_at : right.activity.starts_at;
                  return a.localeCompare(b);
                })
                .map((row) =>
                  row.type === "block" ? (
                    <div
                      key={`block-${row.block.id}`}
                      className="slot is-block"
                      style={{ gridTemplateColumns: "92px 1fr auto" }}
                    >
                      <div>
                        <div className="slot-time">{timeOf(row.block.starts_at)}</div>
                        <div className="tiny faint mono">{timeOf(row.block.ends_at)}</div>
                      </div>
                      <div>
                        <div className="slot-title">{row.block.title}</div>
                        <div className="row" style={{ gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                          <span className="badge">{blockKindLabel(row.block.kind)}</span>
                          <span className="badge">
                            {durationLabel(row.block.starts_at, row.block.ends_at)}
                          </span>
                        </div>
                      </div>
                      <div className="row" style={{ gap: 4, alignSelf: "center" }}>
                        {!LOCKED_BLOCK_KINDS.has(row.block.kind) ? (
                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => void toActivity(row.block)}
                            title="Сделать активностью"
                          >
                            <IconPlus size={13} />
                          </button>
                        ) : null}
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={() => setBlockDraft({ initial: row.block })}
                          title="Дублировать блок"
                        >
                          <IconLayers size={13} />
                        </button>
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => void removeBlock(row.block)}
                          title="Удалить блок"
                        >
                          <IconTrash size={13} />
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div
                      key={`activity-${row.activity.id}`}
                      className="slot"
                      style={{ gridTemplateColumns: "92px 1fr auto" }}
                    >
                      <div>
                        <div className="slot-time">{timeOf(row.activity.starts_at)}</div>
                        <div className="tiny faint mono">{timeOf(row.activity.ends_at)}</div>
                      </div>
                      <div style={{ minWidth: 0 }}>
                        <div className="slot-title">{row.activity.title}</div>
                        {row.activity.description ? (
                          <div className="muted small clamp-2">{row.activity.description}</div>
                        ) : null}
                        <div className="row" style={{ gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                          <span className="badge">{row.activity.place || "место не указано"}</span>
                          <span className="badge">{row.activity.registered_count} записано</span>
                        </div>
                      </div>
                      <div className="row" style={{ gap: 4, alignSelf: "center" }}>
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={() => setMoving(row.activity)}
                          title="Изменить время или место"
                        >
                          <IconEdit size={13} />
                        </button>
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={() => setActivityDraft({ initial: row.activity })}
                          title="Дублировать активность"
                        >
                          <IconPlus size={13} />
                        </button>
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => void removeActivity(row.activity)}
                          title="Удалить активность"
                        >
                          <IconTrash size={13} />
                        </button>
                      </div>
                    </div>
                  ),
                )}
            </div>
          )}
        </div>
      )}

      {activityDraft ? (
        <CreateActivityModal
          event={event}
          date={date}
          initial={activityDraft.initial}
          onClose={() => setActivityDraft(null)}
          onCreated={async () => {
            const duplicated = Boolean(activityDraft.initial);
            setActivityDraft(null);
            await load();
            onScheduleChanged();
            toast.success(duplicated ? "Активность продублирована" : "Активность создана");
          }}
        />
      ) : null}

      {moving ? (
        <MoveActivityModal
          eventId={event.id}
          activity={moving}
          onClose={() => setMoving(null)}
          onMoved={async () => {
            setMoving(null);
            await load();
            onScheduleChanged();
            toast.success("Активность обновлена");
          }}
        />
      ) : null}

      {blockDraft ? (
        <CreateBlockModal
          eventId={event.id}
          date={date}
          initial={blockDraft.initial}
          onClose={() => setBlockDraft(null)}
          onCreated={async () => {
            const duplicated = Boolean(blockDraft.initial);
            setBlockDraft(null);
            await load();
            onScheduleChanged();
            toast.success(duplicated ? "Блок продублирован" : "Блок добавлен");
          }}
        />
      ) : null}

      {copyOpen ? (
        <CopyDayModal
          event={event}
          date={date}
          onClose={() => setCopyOpen(false)}
          onCopied={async () => {
            setCopyOpen(false);
            await load();
            onScheduleChanged();
          }}
        />
      ) : null}
    </div>
  );
}

function MoveActivityModal({
  eventId,
  activity,
  onClose,
  onMoved,
}: {
  eventId: number;
  activity: Activity;
  onClose: () => void;
  onMoved: () => Promise<void>;
}) {
  const toast = useToast();
  const [startsAt, setStartsAt] = useState(toInputValue(activity.starts_at));
  const [endsAt, setEndsAt] = useState(toInputValue(activity.ends_at));
  const [place, setPlace] = useState(activity.place ?? "");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      // Бэкенд заново проверит время и пересечения у записавшихся.
      await api.moveActivity(eventId, activity.id, {
        place: place.trim(),
        starts_at: fromInputValue(startsAt),
        ends_at: fromInputValue(endsAt),
      });
      await onMoved();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось перенести активность");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title="Изменить активность"
      subtitle={activity.title}
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <div className="field-row">
          <Field label="Начало">
            <input className="input" type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} required />
          </Field>
          <Field label="Окончание">
            <input className="input" type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} required />
          </Field>
        </div>
        <Field label="Место" hint="Свободный текст: зал, аудитория или «онлайн»">
          <input
            className="input"
            value={place}
            onChange={(e) => setPlace(e.target.value)}
            placeholder="Главный зал"
            maxLength={120}
          />
        </Field>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Сохраняем…" : "Сохранить"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function CreateBlockModal({
  eventId,
  date,
  initial,
  onClose,
  onCreated,
}: {
  eventId: number;
  date: string;
  initial?: Block;
  onClose: () => void;
  onCreated: () => Promise<void>;
}) {
  const toast = useToast();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [kind, setKind] = useState(initial?.kind ?? "session");
  const [startTime, setStartTime] = useState(initial ? timeOf(initial.starts_at) : "12:00");
  const [endTime, setEndTime] = useState(initial ? timeOf(initial.ends_at) : "13:00");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.createBlock(eventId, {
        title: title.trim(),
        kind: kind as never,
        description: description.trim() || null,
        starts_at: `${date}T${startTime}:00`,
        ends_at: `${date}T${endTime}:00`,
        position: 0,
      });
      await onCreated();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось добавить блок");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={initial ? "Дублировать блок" : "Новый блок"}
      subtitle={dayTitle(date)}
      onClose={onClose}
    >
      <form onSubmit={submit}>
        <Field label="Название">
          <input
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Обед"
            minLength={2}
            maxLength={180}
            required
          />
        </Field>
        <Field label="Тип блока">
          <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(BLOCK_KIND_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <div className="field-row">
          <Field label="Начало" hint="Дата — из выбранного дня">
            <input
              className="input"
              type="time"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              required
            />
          </Field>
          <Field label="Окончание">
            <input
              className="input"
              type="time"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              required
            />
          </Field>
        </div>
        <Field label="Описание" hint="Необязательно">
          <textarea
            className="textarea"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Например: обед для участников и волонтёров"
            maxLength={2000}
          />
        </Field>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy || title.trim().length < 2}>
            {busy ? "Сохраняем…" : initial ? "Создать копию" : "Добавить блок"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function CreateActivityModal({
  event,
  date,
  initial,
  onClose,
  onCreated,
}: {
  event: EventItem;
  date: string;
  initial?: Activity;
  onClose: () => void;
  onCreated: () => Promise<void>;
}) {
  const toast = useToast();
  const [title, setTitle] = useState(initial?.title ?? "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [place, setPlace] = useState(initial?.place ?? "");
  const [startTime, setStartTime] = useState(initial ? timeOf(initial.starts_at) : "10:00");
  const [endTime, setEndTime] = useState(initial ? timeOf(initial.ends_at) : "11:00");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.createActivity(event.id, {
        title: title.trim(),
        description: description.trim() || null,
        place: place.trim() || null,
        starts_at: `${date}T${startTime}:00`,
        ends_at: `${date}T${endTime}:00`,
      });
      await onCreated();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось создать активность");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      title={initial ? "Дублировать активность" : "Новая активность"}
      subtitle={dayTitle(date)}
      onClose={onClose}
      size="lg"
    >
      <form onSubmit={submit}>
        <Field label="Название">
          <input
            className="input"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Воркшоп по React"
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
            placeholder="О чём активность, для кого"
          />
        </Field>
        <div className="field-row">
          <Field label="Начало" hint="Дата — из выбранного дня">
            <input
              className="input"
              type="time"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              required
            />
          </Field>
          <Field label="Окончание">
            <input
              className="input"
              type="time"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              required
            />
          </Field>
        </div>
        <Field label="Место" hint="Необязательно — участник увидит, куда идти">
          <input
            className="input"
            value={place}
            onChange={(e) => setPlace(e.target.value)}
            placeholder="Главный зал, ауд. 3 или онлайн"
            maxLength={120}
          />
        </Field>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy || title.trim().length < 3}>
            {busy ? "Сохраняем…" : initial ? "Создать копию" : "Создать активность"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

/** Копирование всех блоков и активностей выбранного дня в другой день. */
function CopyDayModal({
  event,
  date,
  onClose,
  onCopied,
}: {
  event: EventItem;
  date: string;
  onClose: () => void;
  onCopied: () => Promise<void>;
}) {
  const toast = useToast();
  const options = event.days.filter((day) => day.date !== date);
  const [target, setTarget] = useState(options[0]?.date ?? "");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!target) return;
    setBusy(true);
    try {
      const result = await api.copyDay(event.id, { from_date: date, to_date: target });
      const total = result.blocks_created + result.activities_created;
      toast.success(
        `Скопировано: ${total} — активностей ${result.activities_created}, блоков ${result.blocks_created}`,
      );
      if (result.skipped.length) {
        const preview = result.skipped
          .slice(0, 2)
          .map((item) => `${item.title} — ${item.reason}`)
          .join("; ");
        toast.push(`Пропущено ${result.skipped.length}: ${preview}`, "info");
      }
      await onCopied();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось скопировать день");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Копировать день" subtitle={dayTitle(date)} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label="В какой день" hint="Время блоков и активностей сохранится">
          <select className="select" value={target} onChange={(e) => setTarget(e.target.value)}>
            {options.map((day) => (
              <option key={day.date} value={day.date}>
                {dayTitle(day.date)}
              </option>
            ))}
          </select>
        </Field>
        <div className="hint">
          Занятые залы и события за границами мероприятия будут пропущены — покажем причины.
        </div>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn btn-primary" disabled={busy || !target}>
            {busy ? "Копируем…" : "Копировать"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

/* ── Аналитика ─────────────────────────────────────────────────────────── */

function AnalyticsTab({ event }: Props) {
  const [data, setData] = useState<EventAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    setLoading(true);
    api
      .analytics(event.id)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(e instanceof Error ? e.message : "Аналитика недоступна"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [event.id]);

  if (loading) return <LoadingCards count={4} />;
  if (error) return <div className="error-box">{error}</div>;
  if (!data) return null;

  const topActivities = [...data.activities].sort((a, b) => b.registered - a.registered).slice(0, 8);

  return (
    <div className="stack">
      <div className="grid grid-3">
        <Stat value={data.total_activities} label="активностей" />
        <Stat value={data.total_registered} label="записей" />
      </div>

      <div className="panel">
        <h3 style={{ marginBottom: 14 }}>По дням</h3>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>День</th>
                <th>Акт.</th>
                <th>Записались</th>
              </tr>
            </thead>
            <tbody>
              {data.days.map((d) => (
                <tr key={d.date}>
                  <td>{new Date(`${d.date}T00:00:00`).toLocaleDateString("ru-RU", { day: "numeric", month: "short" })}</td>
                  <td className="mono">{d.activities}</td>
                  <td className="mono">{d.registered}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel">
        <h3 style={{ marginBottom: 14 }}>Самые востребованные активности</h3>
        {topActivities.length === 0 ? (
          <div className="muted small">Пока нет активностей.</div>
        ) : (
          <div className="stack">
            {topActivities.map((a) => (
              <div key={a.activity_id}>
                <div className="row between" style={{ marginBottom: 6, gap: 12 }}>
                  <div style={{ minWidth: 0 }}>
                    <div className="small strong truncate">{a.title}</div>
                    <div className="tiny faint">
                      {dayTitle(isoDate(a.starts_at))} · {timeOf(a.starts_at)} · {a.registered} записано
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/* ── Участники ─────────────────────────────────────────────────────────── */

function ParticipantsTab({ event }: Props) {
  const toast = useToast();
  const [activities, setActivities] = useState<Activity[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [people, setPeople] = useState<Participant[]>([]);
  const [loading, setLoading] = useState(false);
  const [locations, setLocations] = useState<EventLocations | null>(null);
  const [locationsBusy, setLocationsBusy] = useState(false);

  const loadLocations = useCallback(async () => {
    setLocationsBusy(true);
    try {
      setLocations(await api.eventLocations(event.id));
    } catch {
      /* вкладка участников работает и без гео-логов */
    } finally {
      setLocationsBusy(false);
    }
  }, [event.id]);

  // Гео-лог обновляем каждые 15 секунд, пока вкладка открыта.
  useEffect(() => {
    void loadLocations();
    const timer = window.setInterval(() => void loadLocations(), 15000);
    return () => window.clearInterval(timer);
  }, [loadLocations]);

  // Общий обработчик скачивания CSV: ловит ошибку и показывает тост вместо
  // «тихого» unhandled rejection (раньше промис запускался в огонь-и-забыл).
  const downloadCsv = async (run: () => Promise<void>, what: string) => {
    try {
      await run();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : `Не удалось выгрузить ${what}`);
    }
  };

  useEffect(() => {
    api
      .activities(event.id)
      .then((list) => {
        setActivities(list);
        if (list[0]) setSelected(list[0].id);
      })
      .catch((e) => toast.error(e instanceof Error ? e.message : "Не удалось загрузить активности"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [event.id]);

  useEffect(() => {
    if (!selected) return;
    let alive = true;
    setLoading(true);
    api
      .participants(selected)
      .then((p) => alive && setPeople(p))
      .catch((e) => alive && toast.error(e instanceof Error ? e.message : "Не удалось загрузить участников"))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);

  const checkedIn = people.filter((p) => p.checked_in).length;

  return (
    <div className="stack">
      <div className="panel">
        <div className="row between">
          <div>
            <h3>Участники</h3>
            <div className="muted small" style={{ marginTop: 4 }}>
              Спец-ID участника — короткий код для бейджа. E-mail участникам не показывается.
            </div>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button className="btn btn-ghost" onClick={() => void downloadCsv(() => api.downloadParticipantsCsv(event.id), "участников")}>
              <IconDownload size={16} /> Участники CSV
            </button>
            <button className="btn btn-ghost" onClick={() => void downloadCsv(() => api.downloadScheduleCsv(event.id), "расписания")}>
              <IconDownload size={16} /> Расписание CSV
            </button>
          </div>
        </div>
      </div>

      <div className="row" style={{ gap: 8 }}>
        <select
          className="select"
          style={{ maxWidth: 420 }}
          value={selected ?? ""}
          onChange={(e) => setSelected(Number(e.target.value))}
        >
          {activities.map((a) => (
            <option key={a.id} value={a.id}>
              {timeOf(a.starts_at)} · {a.title} ({a.registered_count}/{a.capacity})
            </option>
          ))}
        </select>
        {people.length ? (
          <span className="badge">
            <IconUsers size={12} /> {people.length} записано · {checkedIn} пришли
          </span>
        ) : null}
      </div>

      <div className="panel">
        {loading ? (
          <Spinner label="Загружаем участников…" />
        ) : activities.length === 0 ? (
          <EmptyState icon="👥" title="Активностей нет" text="Создайте активность — участники появятся после записи." />
        ) : people.length === 0 ? (
          <EmptyState icon="📭" title="Пока никто не записан" text="Ссылку на мероприятие можно отправить участникам." />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Спец-ID</th>
                  <th>Имя</th>
                  <th>Логин</th>
                  <th>Присутствие</th>
                </tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr key={p.id}>
                    <td className="mono">{p.public_id || `ID-${p.id}`}</td>
                    <td className="strong">{p.full_name}</td>
                    <td className="muted">{p.username}</td>
                    <td>
                      {p.checked_in ? (
                        <span className="badge badge-ok">пришёл</span>
                      ) : (
                        <span className="badge">ожидается</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="panel">
        <div className="row between" style={{ gap: 10 }}>
          <div>
            <h3>Геопозиция участников</h3>
            <div className="muted small" style={{ marginTop: 4 }}>
              Только записанные. Хранение: {locations?.retention_days ?? 0} дн. Обновление
              каждые 15 секунд.
            </div>
          </div>
          <button
            className="btn btn-ghost"
            disabled={locationsBusy}
            onClick={() => void loadLocations()}
          >
            {locationsBusy ? "Обновляем…" : "Обновить"}
          </button>
        </div>

        {locations?.latitude == null || locations?.longitude == null ? (
          <div className="hint" style={{ marginTop: 8 }}>
            Координаты площадки не заданы — расстояние недоступно. Укажите их во вкладке
            «Настройки».
          </div>
        ) : null}

        {!locations ? (
          <Spinner label="Загружаем геопозиции…" />
        ) : locations.items.length === 0 ? (
          <EmptyState
            icon="📍"
            title="Пока нет координат"
            text="Участники увидят кнопку «Поделиться геопозицией» после записи."
          />
        ) : (
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Участник</th>
                  <th>Спец-ID</th>
                  <th>Расстояние</th>
                  <th>Координаты</th>
                  <th>Точность</th>
                  <th>Обновлено</th>
                </tr>
              </thead>
              <tbody>
                {locations.items.map((p) => (
                  <tr key={p.user_id}>
                    <td className="strong">{p.full_name}</td>
                    <td className="mono">{p.public_id || `ID-${p.user_id}`}</td>
                    <td>{p.distance_km != null ? `${p.distance_km} км` : "—"}</td>
                    <td className="mono">
                      {p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}
                    </td>
                    <td>{p.accuracy != null ? `±${Math.round(p.accuracy)} м` : "—"}</td>
                    <td className="muted small">
                      {new Date(p.created_at).toLocaleString("ru-RU")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {locations?.latitude != null && locations?.longitude != null ? (
        <EventMap
          latitude={locations.latitude}
          longitude={locations.longitude}
          title={event.title}
          points={locations.items.map((p) => ({
            latitude: p.latitude,
            longitude: p.longitude,
            label: p.full_name,
            hint: p.distance_km != null ? `${p.distance_km} км от площадки` : undefined,
          }))}
          height={360}
          showRouteButtons={false}
        />
      ) : null}
    </div>
  );
}

function SettingsTab({ event, onEventChanged }: Props) {
  const toast = useToast();
  const navigate = useNavigate();
  const { user } = useAuth();
  const draftKey = `ef-event-draft:${event.id}`;

  // Черновик настроек живёт в sessionStorage: переключение вкладок размонтирует
  // форму (F3), и без черновика правки пропадали бы без предупреждения.
  // При успешном сохранении черновик стирается.
  const readDraft = (): Record<string, unknown> | null => {
    try {
      const raw = sessionStorage.getItem(draftKey);
      return raw ? (JSON.parse(raw) as Record<string, unknown>) : null;
    } catch {
      return null;
    }
  };
  const draft = readDraft();

  const [title, setTitle] = useState<string>(typeof draft?.title === "string" ? draft.title : event.title);
  const [description, setDescription] = useState<string>(
    typeof draft?.description === "string" ? draft.description : event.description || "",
  );
  const [address, setAddress] = useState<string>(
    typeof draft?.address === "string" ? draft.address : event.address || "",
  );
  const [latitude, setLatitude] = useState<string>(
    draft?.latitude != null
      ? String(draft.latitude)
      : event.latitude != null
        ? String(event.latitude)
        : "",
  );
  const [longitude, setLongitude] = useState<string>(
    draft?.longitude != null
      ? String(draft.longitude)
      : event.longitude != null
        ? String(event.longitude)
        : "",
  );
  const [scale, setScale] = useState<EventScale>(
    (typeof draft?.scale === "string" && draft.scale in SCALE_LIMITS ? (draft.scale as EventScale) : undefined) ??
      ((event.scale as EventScale) || "small"),
  );
  const [published, setPublished] = useState<boolean>(
    typeof draft?.published === "boolean" ? draft.published : event.is_published,
  );
  const [teamsEnabled, setTeamsEnabled] = useState<boolean>(
    typeof draft?.teamsEnabled === "boolean" ? draft.teamsEnabled : Boolean(event.teams_enabled),
  );
  const [startsAt, setStartsAt] = useState<string>(
    typeof draft?.startsAt === "string" ? draft.startsAt : toInputValue(event.starts_at),
  );
  const [endsAt, setEndsAt] = useState<string>(
    typeof draft?.endsAt === "string" ? draft.endsAt : toInputValue(event.ends_at),
  );
  const [busy, setBusy] = useState(false);
  const [invite, setInvite] = useState<EventInvite | null>(null);

  // Пишем черновик при каждом изменении (кроме успешного сохранения).
  const persistDraft = () => {
    try {
      sessionStorage.setItem(
        draftKey,
        JSON.stringify({ title, description, address, latitude, longitude, scale, published, teamsEnabled, startsAt, endsAt }),
      );
    } catch {
      /* sessionStorage переполнен/запрещён — черновик теряется, но не ломаем форму */
    }
  };
  const clearDraft = () => {
    try {
      sessionStorage.removeItem(draftKey);
    } catch {
      /* ignore */
    }
  };

  // Персист при каждом изменении полей: переключение вкладки/перезагрузка
  // не должны стирать введённые, но не сохранённые правки.
  useEffect(() => {
    persistDraft();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [title, description, address, latitude, longitude, scale, published, teamsEnabled, startsAt, endsAt]);

  // Общий обработчик скачивания CSV: ловит ошибку и показывает тост вместо
  // «тихого» unhandled rejection (раньше промис запускался в огонь-и-забыл).
  const downloadCsv = async (run: () => Promise<void>, what: string) => {
    try {
      await run();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : `Не удалось выгрузить ${what}`);
    }
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const latNum = latitude.trim() ? Number(latitude) : null;
    const lonNum = longitude.trim() ? Number(longitude) : null;
    if ((latNum === null) !== (lonNum === null)) {
      toast.error("Укажите обе координаты: широту и долготу");
      return;
    }
    if (latNum !== null && (Number.isNaN(latNum) || latNum < -90 || latNum > 90)) {
      toast.error("Широта должна быть от -90 до 90");
      return;
    }
    if (lonNum !== null && (Number.isNaN(lonNum) || lonNum < -180 || lonNum > 180)) {
      toast.error("Долгота должна быть от -180 до 180");
      return;
    }
    setBusy(true);
    try {
      await api.updateEvent(event.id, {
        title: title.trim(),
        description: description.trim() || null,
        address: address.trim() || null,
        latitude: latNum,
        longitude: lonNum,
        starts_at: fromInputValue(startsAt),
        ends_at: fromInputValue(endsAt),
        is_published: published,
        scale,
        teams_enabled: teamsEnabled,
      });
      toast.success("Мероприятие сохранено");
      clearDraft();
      await onEventChanged();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось сохранить");
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Удалить мероприятие «${event.title}» со всеми активностями?`)) return;
    try {
      await api.deleteEvent(event.id);
      clearDraft();
      toast.success("Мероприятие удалено");
      navigate("/admin");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось удалить");
    }
  };

  const loadInvite = async () => {
    try {
      setInvite(await api.invite(event.id));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось получить ссылку");
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success("Скопировано");
    } catch {
      toast.error("Браузер не дал скопировать — выделите вручную");
    }
  };

  const publicUrl = `${window.location.origin}${window.location.pathname}#/event/${event.id}`;

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0,1.5fr) minmax(280px,1fr)", alignItems: "start" }}>
      <form className="panel" onSubmit={save}>
        <h3 style={{ marginBottom: 16 }}>Настройки мероприятия</h3>

        <Field label="Название">
          <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} minLength={3} maxLength={180} required />
        </Field>
        <Field label="Описание">
          <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <Field label="Адрес" hint="Адрес подставится в ссылку на Яндекс.Карты — одна карта на всё мероприятие">
          <input className="input" value={address} onChange={(e) => setAddress(e.target.value)} maxLength={255} />
        </Field>
        <Field
          label="Координаты площадки"
          hint="Широта и долгота — для карты 2D/3D и расстояний участников. Необязательно."
        >
          <div className="row" style={{ gap: 8 }}>
            <input
              className="input"
              inputMode="decimal"
              placeholder="Широта, напр. 55.75124"
              value={latitude}
              onChange={(e) => setLatitude(e.target.value)}
            />
            <input
              className="input"
              inputMode="decimal"
              placeholder="Долгота, напр. 37.61842"
              value={longitude}
              onChange={(e) => setLongitude(e.target.value)}
            />
          </div>
        </Field>
        <Field
          label="Масштаб"
          hint="Менять можно, если существующие активности не превышают новый лимит"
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
            <input className="input" type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} required />
          </Field>
          <Field label="Окончание">
            <input className="input" type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} required />
          </Field>
        </div>

        <label className="checkbox" style={{ marginBottom: 16 }}>
          <input type="checkbox" checked={published} onChange={(e) => setPublished(e.target.checked)} />
          <span>
            Опубликовать в программе
            <span className="tiny faint" style={{ display: "block" }}>
              Черновик виден только вам.
            </span>
          </span>
        </label>

        <label className="checkbox" style={{ marginBottom: 16 }}>
          <input type="checkbox" checked={teamsEnabled} onChange={(e) => setTeamsEnabled(e.target.checked)} />
          <span>
            Команды участников
            <span className="tiny faint" style={{ display: "block" }}>
              Участники смогут объединяться в команды и вступать по коду.
            </span>
          </span>
        </label>

        <div className="row" style={{ justifyContent: "space-between" }}>
          <button type="button" className="btn btn-danger" onClick={() => void remove()}>
            <IconTrash size={15} /> Удалить мероприятие
          </button>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Сохраняем…" : "Сохранить"}
          </button>
        </div>
      </form>

      <div className="stack">
        <div className="panel">
          <h3 style={{ marginBottom: 10, fontSize: 16 }}>
            <IconLink size={15} /> Ссылка для участников
          </h3>
          <div className="code-block">{publicUrl}</div>
          <button className="btn btn-ghost btn-block" style={{ marginTop: 10 }} onClick={() => void copy(publicUrl)}>
            Скопировать ссылку
          </button>

          {event.is_private ? (
            <>
              <div className="divider" />
              <div className="muted small" style={{ marginBottom: 8 }}>
                Закрытое мероприятие: без токена-приглашения карточка отдаёт 404.
              </div>
              {invite ? (
                <>
                  <div className="code-block">{invite.invite_url}</div>
                  <button
                    className="btn btn-ghost btn-block"
                    style={{ marginTop: 8 }}
                    onClick={() => void copy(`${window.location.origin}${invite.invite_url}`)}
                  >
                    Скопировать приглашение
                  </button>
                </>
              ) : (
                <button className="btn btn-primary btn-block" onClick={() => void loadInvite()}>
                  Получить токен-приглашение
                </button>
              )}
            </>
          ) : null}
        </div>

        <div className="panel">
          <h3 style={{ marginBottom: 10, fontSize: 16 }}>Выгрузки</h3>
          <div className="stack-sm">
            <button className="btn btn-ghost btn-block" onClick={() => void downloadCsv(() => api.downloadParticipantsCsv(event.id), "участников")}>
              <IconDownload size={15} /> Участники (CSV для Excel)
            </button>
            <button className="btn btn-ghost btn-block" onClick={() => void downloadCsv(() => api.downloadScheduleCsv(event.id), "расписания")}>
              <IconDownload size={15} /> Расписание (CSV для Excel)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export type { Tab as EventManageTab };
export { BLOCK_KIND_LABELS };
