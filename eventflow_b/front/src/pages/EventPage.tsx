// Страница мероприятия: описание сверху, ниже дни и расписание дня,
// в самом низу — комментарии. Организатор сразу видит QR-сканер «ЕСТЬ/НЕТ»,
// а участник — одну кнопку записи на всё событие.
import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem, LocationShareResult, MyLocation, Room, ScheduleItem, ScheduleResponse } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import {
  blockKindLabel,
  dateRange,
  dayTitle,
  durationLabel,
  isoDate,
  timeOf,
} from "../lib/format";
import { Reactions } from "../components/Reactions";
import { QrModal } from "../components/QrModal";
import { PosterModal } from "../components/PosterModal";
import { Comments } from "../components/Comments";
import { EventMap } from "../components/EventMap";
import { QuickCheckIn } from "../components/QuickCheckIn";
import { TeamsPanel } from "../components/TeamsPanel";
import { EmptyState, PageHead, Spinner } from "../components/ui";
import { EventManage } from "./EventManage";
import {
  IconCalendar,
  IconChart,
  IconCheck,
  IconDoor,
  IconDownload,
  IconGrid,
  IconLayers,
  IconLink,
  IconPin,
  IconQr,
  IconSettings,
  IconShield,
  IconUsers,
} from "../components/Icons";

type Tab = "program" | "plan" | "analytics" | "participants" | "staff" | "settings";

function initials(name?: string | null) {
  const source = (name || "").trim();
  if (!source) return "EF";
  return source
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function EventPage() {
  const { id } = useParams();
  const eventId = Number(id);
  const [searchParams, setSearchParams] = useSearchParams();
  const accessToken = searchParams.get("token") || undefined;

  const { user, isAdmin } = useAuth();
  const toast = useToast();

  const [event, setEvent] = useState<EventItem | null>(null);
  const [schedule, setSchedule] = useState<ScheduleResponse | null>(null);
  const [rooms, setRooms] = useState<Room[]>([]);
  const [date, setDate] = useState<string>(searchParams.get("day") || "");
  const [myIds, setMyIds] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<Tab>(() => {
    const fromUrl = searchParams.get("tab");
    return fromUrl === "plan" || fromUrl === "analytics" || fromUrl === "participants" || fromUrl === "staff" || fromUrl === "settings"
      ? fromUrl
      : "program";
  });
  const [busy, setBusy] = useState(false);
  const [qr, setQr] = useState<{ title: string; subtitle?: string } | null>(null);
  const [showPoster, setShowPoster] = useState(false);

  // Геопозиция: показываем состояние разрешения и результат последней отправки.
  const [geoPermission, setGeoPermission] = useState<"granted" | "denied" | "prompt" | "unknown">("unknown");
  const [geoBusy, setGeoBusy] = useState(false);
  const [geoResult, setGeoResult] = useState<LocationShareResult | null>(null);
  const [geoError, setGeoError] = useState("");
  // Сохранённая «моя» геопозиция — чтобы сразу строить маршрут до площадки.
  const [profileLocation, setProfileLocation] = useState<MyLocation | null>(null);

  // Вкладка и выбранный день живут в URL: после перезагрузки/назад-вперёд
  // пользователь возвращается туда же, а не на «Программу» по умолчанию.
  const changeTab = useCallback(
    (next: Tab) => {
      setTab(next);
      const params = new URLSearchParams(searchParams);
      if (next === "program") params.delete("tab");
      else params.set("tab", next);
      setSearchParams(params, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const changeDate = useCallback(
    (next: string) => {
      setDate(next);
      const params = new URLSearchParams(searchParams);
      if (next) params.set("day", next);
      else params.delete("day");
      setSearchParams(params, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const isOwner = Boolean(user && event && event.organizer_id === user.id);
  const myRole = event?.my_role ?? null;
  const canManage = isOwner || myRole === "manager";
  const canCheckIn = canManage || myRole === "checker";

  // Состояние разрешения на геолокацию: показываем «разрешено/запрещено/спросит».
  useEffect(() => {
    if (!navigator.permissions?.query) return;
    let alive = true;
    navigator.permissions
      .query({ name: "geolocation" as PermissionName })
      .then((status) => {
        if (!alive) return;
        setGeoPermission(status.state as "granted" | "denied" | "prompt");
        status.onchange = () =>
          setGeoPermission(status.state as "granted" | "denied" | "prompt");
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  // Сохранённая локация нужна для маршрута «как добраться».
  useEffect(() => {
    if (!user) {
      setProfileLocation(null);
      return;
    }
    let alive = true;
    api
      .myLocation()
      .then((saved) => alive && setProfileLocation(saved))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [user]);

  const shareEvent = useCallback(async () => {
    let base = `${window.location.origin}${window.location.pathname}`;
    try {
      // Публичный адрес сайта строит бэкенд (тот же, что в QR): если страницу
      // открыли через localhost, наружу уходит сетевой адрес 192.168.x.x.
      const info = await api.siteLink();
      if (info.url) base = info.url;
    } catch {
      // бэк недоступен — оставляем текущий адрес
    }
    const url = `${base}#/event/${eventId}`;
    const data = {
      title: event?.title || "EventFlow",
      text: event?.description || undefined,
      url,
    };
    try {
      if (typeof navigator.share === "function") {
        await navigator.share(data);
        return;
      }
      await navigator.clipboard.writeText(url);
      toast.push("Ссылка на мероприятие скопирована", "ok");
    } catch {
      // Пользователь отменил системный диалог — ничего не делаем.
    }
  }, [eventId, event?.title, event?.description, toast]);

  const loadMine = useCallback(async () => {
    if (!user) {
      setMyIds(new Set());
      return;
    }
    try {
      const list = await api.mySchedule();
      setMyIds(new Set(list.map((s) => s.activity.id)));
    } catch {
      /* расписание не критично для просмотра */
    }
  }, [user]);

  const loadSchedule = useCallback(async () => {
    const data = await api.schedule(eventId, undefined, accessToken);
    setSchedule(data);
    return data;
  }, [eventId, accessToken]);

  const loadAll = useCallback(async () => {
    const data = await loadSchedule();
    await loadMine();
    // После записи/отмены перечитываем и само событие: счётчик участников и
    // флаг limit_reached на странице должны обновиться, а не ждать перезагрузки.
    await api
      .getEvent(eventId, accessToken)
      .then(setEvent)
      .catch(() => undefined);
    return data;
  }, [loadSchedule, loadMine, eventId, accessToken]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    api
      .getEvent(eventId, accessToken)
      .then(async (ev) => {
        if (!alive) return;
        setEvent(ev);
        if (isAdmin && user && ev.organizer_id === user.id) {
          const list = await api.rooms(eventId).catch(() => [] as Room[]);
          if (alive) setRooms(list);
        }
        const data = await api.schedule(eventId, undefined, accessToken);
        if (!alive) return;
        setSchedule(data);
        const first = data.items[0];
        // День из URL важнее «первого дня по умолчанию»: при переходе по ссылке
        // с ?day= пользователь попадает на нужный день, а не сбрасывается на первый.
        if (first && !searchParams.get("day")) setDate(isoDate(first.starts_at));
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : "Мероприятие не найдено"))
      .finally(() => alive && setLoading(false));
    void loadMine();
    return () => {
      alive = false;
    };
  }, [eventId, accessToken, isAdmin, loadMine]);

  const refreshRooms = useCallback(async () => {
    const list = await api.rooms(eventId).catch(() => [] as Room[]);
    setRooms(list);
  }, [eventId]);

  // В расписании показываем и активности, и блоки плана дня: обед, регистрация
  // и открытие идут как ориентиры по времени — без записи и без мест.
  const items = useMemo(() => schedule?.items ?? [], [schedule]);

  /** Дни, в которых реально что-то есть (пустые дни не показываем). */
  const dates = useMemo(() => {
    const seen = new Set<string>();
    for (const item of items) seen.add(isoDate(item.starts_at));
    return [...seen].sort();
  }, [items]);

  const itemsOfDay = useMemo(
    () => items.filter((item) => isoDate(item.starts_at) === date),
    [items, date],
  );

  const activities = useMemo(
    () => items.filter((item) => item.type === "activity" && item.id),
    [items],
  );

  const myActivityIds = useMemo(
    () => activities.filter((a) => a.id && myIds.has(a.id)).map((a) => a.id as number),
    [activities, myIds],
  );

  const joined = myActivityIds.length;
  const total = activities.length;
  const isParticipant = joined > 0;

  // Лимит мероприятия — по уникальным участникам, а не по сумме мест активностей.
  const limitReached = Boolean(event?.limit_reached) && !isParticipant;

  const registeredTotal = activities.reduce((sum, a) => sum + (a.registered_count ?? 0), 0);

  /** Одна кнопка: записать на все активности. */
  const enroll = async () => {
    if (!user) {
      toast.push("Войдите, чтобы записаться", "info");
      return;
    }
    if (limitReached) {
      toast.push("Лимит мероприятия исчерпан — свободных мест нет", "info");
      return;
    }
    if (!activities.length) {
      toast.push("В программе пока нет активностей — записаться пока некуда", "info");
      return;
    }
    setBusy(true);
    let added = 0;
    const problems: string[] = [];
    try {
      for (const item of activities) {
        const activityId = item.id as number;
        if (myIds.has(activityId)) continue;
        try {
          await api.registerOn(activityId);
          added += 1;
        } catch (e) {
          problems.push(`${item.title} — ${e instanceof Error ? e.message : "ошибка"}`);
        }
      }
      await loadAll();
      if (added > 0) {
        toast.success(`Готово: вы в мероприятии, записано активностей — ${added}`);
      }
      if (problems.length > 0) {
        toast.push(
          `Не удалось записаться на ${problems.length}: ${problems.slice(0, 2).join("; ")}${
            problems.length > 2 ? "…" : ""
          }`,
          "info",
        );
      }
      if (added === 0 && problems.length === 0) {
        toast.push("Вы уже записаны на все активности мероприятия", "info");
      }
    } finally {
      setBusy(false);
    }
  };

  const leaveEvent = async () => {
    if (!window.confirm("Отменить участие во всём мероприятии? Записи на активности будут удалены.")) {
      return;
    }
    setBusy(true);
    let cancelled = 0;
    const problems: string[] = [];
    try {
      for (const activityId of myActivityIds) {
        try {
          await api.cancelRegistration(activityId);
          cancelled += 1;
        } catch (e) {
          problems.push(e instanceof Error ? e.message : "ошибка");
        }
      }
      await loadAll();
      if (problems.length === 0) {
        toast.success("Вы больше не участвуете в мероприятии");
      } else {
        toast.push(
          `Отменено ${cancelled} из ${myActivityIds.length}. Не удалось: ${problems.slice(0, 2).join("; ")}${
            problems.length > 2 ? "…" : ""
          }`,
          "info",
        );
      }
    } finally {
      setBusy(false);
    }
  };

  if (error) {
    return (
      <EmptyState
        icon="🔒"
        title="Мероприятие недоступно"
        text={error}
        action={
          <Link to="/program" className="btn btn-ghost">
            К программе
          </Link>
        }
      />
    );
  }

  const shareGeo = () => {
    setGeoError("");
    if (!navigator.geolocation) {
      setGeoError("Браузер не поддерживает геолокацию.");
      return;
    }
    if (
      !window.confirm(
        "Координаты сохранятся на сервере (по умолчанию до 7 дней) и будут видны организатору. Отправить?",
      )
    ) {
      return;
    }
    setGeoBusy(true);
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        try {
          const result = await api.shareLocation(
            eventId,
            position.coords.latitude,
            position.coords.longitude,
            position.coords.accuracy,
          );
          setGeoResult(result);
          setGeoPermission("granted");
          toast.success(
            result.distance_km != null
              ? `Вы в ${result.distance_km} км от площадки`
              : "Координаты сохранены",
          );
        } catch (err) {
          setGeoError(err instanceof Error ? err.message : "Не удалось сохранить координаты");
        } finally {
          setGeoBusy(false);
        }
      },
      (err) => {
        setGeoBusy(false);
        if (err.code === err.PERMISSION_DENIED) {
          setGeoPermission("denied");
          setGeoError("Доступ к геолокации запрещён. Разрешите его в настройках браузера.");
        } else {
          setGeoError("Не удалось определить координаты. Попробуйте ещё раз.");
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  };

  const removeGeo = async () => {
    setGeoBusy(true);
    setGeoError("");
    try {
      await api.deleteMyLocation(eventId);
      setGeoResult(null);
      toast.push("Ваши координаты удалены", "ok");
    } catch (err) {
      setGeoError(err instanceof Error ? err.message : "Не удалось удалить координаты");
    } finally {
      setGeoBusy(false);
    }
  };

  if (loading || !event) return <Spinner label="Загружаем мероприятие…" />;
  const adminTabs: { key: Tab; label: string; icon: ReactNode; ownerOnly?: boolean }[] = [
    { key: "program", label: "Программа", icon: <IconCalendar size={15} /> },
    { key: "plan", label: "План дня", icon: <IconLayers size={15} /> },
    { key: "analytics", label: "Аналитика", icon: <IconChart size={15} /> },
    { key: "participants", label: "Участники", icon: <IconUsers size={15} /> },
    { key: "staff", label: "Команда", icon: <IconShield size={15} />, ownerOnly: true },
    { key: "settings", label: "Настройки", icon: <IconSettings size={15} />, ownerOnly: true },
  ];

  const organizer = event.organizer;

  return (
    <div>
      <div className="row" style={{ gap: 8, marginBottom: 14 }}>
        <Link to="/program" className="link-btn small">
          ← Программа
        </Link>
      </div>

      {/* 1. Сверху — описание и ключевые параметры мероприятия. */}
      <PageHead
        eyebrow={dateRange(event.starts_at, event.ends_at)}
        title={event.title}
        lead={event.description || undefined}
        actions={
          <>
            {event.maps_url ? (
              <a className="btn btn-ghost" href={event.maps_url} target="_blank" rel="noreferrer">
                <IconPin size={16} /> На карте
              </a>
            ) : null}
            <button className="btn btn-ghost" onClick={() => void shareEvent()}>
              <IconLink size={16} /> Поделиться
            </button>
            <button className="btn btn-ghost" onClick={() => setShowPoster(true)}>
              <IconDownload size={16} /> Постер
            </button>
            {user && !isAdmin ? (
              <button
                className="btn btn-ghost"
                onClick={() => setQr({ title: "QR-визитка профиля", subtitle: user.public_code || undefined })}
              >
                <IconQr size={16} /> Мой QR
              </button>
            ) : null}
          </>
        }
      />

      <div className="event-meta">
        <span className="badge badge-accent">
          <IconCalendar size={12} /> {dates.length || event.days_count} дн.
        </span>
        <span className={`badge scale-badge scale-${event.scale || "small"}`}>
          <IconShield size={12} /> {event.scale_name || "Маленькое"} · до {event.capacity_limit ?? 120}
        </span>
        <span className="badge">
          <IconGrid size={12} /> {total} активностей
        </span>
        <span className={`badge${event.limit_reached ? " badge-danger" : ""}`}>
          <IconUsers size={12} /> участников: {event.registered_users ?? 0} /{" "}
          {event.capacity_limit ?? 120}
        </span>
        {event.is_private ? <span className="badge badge-warn">по приглашению</span> : null}
        {!event.is_published && isOwner ? <span className="badge badge-danger">черновик</span> : null}
        {event.address ? (
          <span className="muted small row-tight">
            <IconPin size={14} /> {event.address}
          </span>
        ) : null}
      </div>

      {/* Карточка организатора: имя ведёт в публичный профиль. */}
      {organizer ? (
        <div className="organizer-strip">
          <span className="avatar organizer-avatar">
            {organizer.avatar_url ? (
              <img src={organizer.avatar_url} alt="" />
            ) : (
              initials(organizer.full_name || organizer.username)
            )}
          </span>
          <div>
            <div className="tiny faint">Организатор</div>
            <div className="row" style={{ gap: 7 }}>
              {organizer.public_code ? (
                <Link to={`/profile/${organizer.public_code}`} className="strong">
                  {organizer.org_name || organizer.full_name || organizer.username}
                </Link>
              ) : (
                <span className="strong">{organizer.org_name || organizer.full_name}</span>
              )}
              {organizer.organizer_plus ? <span className="badge badge-plus">Организатор+</span> : null}
            </div>
          </div>
        </div>
      ) : null}

      {/* Карта площадки: 2D-схема и 3D-спутник + своя точка после согласия. */}
      {event.latitude != null && event.longitude != null ? (
        <div style={{ marginTop: 16 }}>
          <EventMap
            latitude={event.latitude}
            longitude={event.longitude}
            title={event.title}
            origin={
              profileLocation
                ? { latitude: profileLocation.latitude, longitude: profileLocation.longitude }
                : geoResult
                  ? { latitude: geoResult.latitude, longitude: geoResult.longitude }
                  : null
            }
            points={
              geoResult
                ? [
                    {
                      latitude: geoResult.latitude,
                      longitude: geoResult.longitude,
                      label: "Вы здесь",
                    },
                  ]
                : []
            }
          />
        </div>
      ) : null}

      {/* 2. Управление для организатора или менеджера, запись для участника. */}
      {canManage ? (
        <div className="enroll-bar">
          <div style={{ minWidth: 0 }}>
            <div className="strong row-tight" style={{ gap: 8 }}>
              <IconSettings size={16} /> {isOwner ? "Вы организатор этого мероприятия" : "Вы менеджер этого мероприятия"}
            </div>
            <div className="muted small">
              {total > 0
                ? `В программе ${total} активностей · записей участников: ${registeredTotal}`
                : "Программа пока пустая — добавьте активности и план дня"}
            </div>
          </div>
          <div className="grow" />
          <button className="btn btn-primary" onClick={() => changeTab("plan")}>
            {total > 0 ? "Управлять программой" : "Добавить расписание"}
          </button>
          <button className="btn btn-ghost" onClick={() => changeTab("participants")}>
            <IconUsers size={16} /> Участники
          </button>
        </div>
      ) : myRole === "checker" ? (
        <div className="enroll-bar">
          <div style={{ minWidth: 0 }}>
            <div className="strong row-tight" style={{ gap: 8 }}>
              <IconSettings size={16} /> Вы проверяющий этого мероприятия
            </div>
            <div className="muted small">Отмечаете вход участников — сканер ниже</div>
          </div>
          <div className="grow" />
        </div>
      ) : isAdmin ? (
        <div className="enroll-bar">
          <div style={{ minWidth: 0 }}>
            <div className="strong row-tight" style={{ gap: 8 }}>
              <IconSettings size={16} /> Вы организатор
            </div>
            <div className="muted small">
              Организаторы создают и управляют мероприятиями — запись для участников
            </div>
          </div>
          <div className="grow" />
        </div>
      ) : (
        <div className="enroll-bar">
          <div style={{ minWidth: 0 }}>
            {isParticipant ? (
              <>
                <div className="strong row-tight" style={{ gap: 8 }}>
                  <IconCheck size={16} /> Вы участвуете
                </div>
                <div className="muted small">
                  Записаны на {joined} из {total} активностей · QR-билеты в «Моём расписании»
                </div>
              </>
            ) : (
              <>
                <div className="strong">Запись на мероприятие</div>
                <div className="muted small">
                  {user
                    ? "Одна кнопка — записываем на все активности"
                    : "Войдите, чтобы записаться на мероприятие"}
                </div>
              </>
            )}
          </div>
          <div className="grow" />
          {!user ? (
            <Link to="/login" className="btn btn-primary">
              Войти и записаться
            </Link>
          ) : isParticipant ? (
            <>
              {joined < total ? (
                <button className="btn btn-primary" disabled={busy} onClick={() => void enroll()}>
                  {busy ? "Записываем…" : `Дописать на остальные (${total - joined})`}
                </button>
              ) : null}
              <Link to="/schedule" className="btn btn-ghost">
                <IconQr size={16} /> Мои билеты
              </Link>
              <button className="btn btn-danger" disabled={busy} onClick={() => void leaveEvent()}>
                {busy ? "…" : "Отменить участие"}
              </button>
            </>
          ) : (
            <button
              className="btn btn-primary btn-lg"
              disabled={busy || limitReached}
              onClick={() => void enroll()}
            >
              {busy
                ? "Записываем…"
                : limitReached
                  ? "Лимит мероприятия исчерпан"
                  : "Записаться на мероприятие"}
            </button>
          )}
        </div>
      )}

      {/* Геопозиция: только для записанных, только по кнопке и с согласием. */}
      {user && isParticipant ? (
        <div className="panel" style={{ marginTop: 16 }}>
          <div className="row between" style={{ gap: 12, alignItems: "flex-start" }}>
            <div>
              <div className="strong">Геопозиция и расстояние</div>
              <div className="muted small" style={{ marginTop: 4 }}>
                Координаты отправляются только по кнопке и видны организатору. Их можно удалить
                в любой момент.
              </div>
            </div>
            <span
              className={`badge${
                geoPermission === "granted"
                  ? " badge-ok"
                  : geoPermission === "denied"
                    ? " badge-danger"
                    : ""
              }`}
            >
              {geoPermission === "granted"
                ? "гео разрешено"
                : geoPermission === "denied"
                  ? "гео запрещено"
                  : geoPermission === "prompt"
                    ? "гео спросит"
                    : "гео не проверено"}
            </span>
          </div>
          <div className="row" style={{ gap: 8, marginTop: 12 }}>
            <button className="btn btn-primary" disabled={geoBusy} onClick={shareGeo}>
              {geoBusy ? "Определяем…" : "Поделиться геопозицией"}
            </button>
            {geoResult ? (
              <button className="btn btn-ghost" disabled={geoBusy} onClick={() => void removeGeo()}>
                Удалить мои координаты
              </button>
            ) : null}
            {geoResult?.distance_km != null ? (
              <span className="badge badge-accent">до площадки: {geoResult.distance_km} км</span>
            ) : null}
          </div>
          {geoResult && geoResult.distance_km == null ? (
            <div className="hint" style={{ marginTop: 8 }}>
              Координаты площадки не заданы — расстояние не посчитать.
            </div>
          ) : null}
          {geoError ? (
            <div className="error-box" style={{ marginTop: 10 }}>{geoError}</div>
          ) : null}
        </div>
      ) : null}

      {/* Быстрый сканер для команды события: крупное «ЕСТЬ / НЕТ» без списков. */}
      {canCheckIn ? (
        <div style={{ marginBottom: 22 }}>
          <QuickCheckIn eventId={eventId} compact />
        </div>
      ) : null}

      {canManage ? (
        <div className="tabs" style={{ marginBottom: 20 }}>
          {adminTabs
            .filter((t) => !t.ownerOnly || isOwner)
            .map((t) => (
            <button
              key={t.key}
              className={`tab${tab === t.key ? " active" : ""}`}
              onClick={() => changeTab(t.key)}
            >
              <span className="row-tight" style={{ gap: 7 }}>
                {t.icon}
                {t.label}
              </span>
            </button>
          ))}
        </div>
      ) : null}

      {/* 3. Дни и расписание выбранного дня. */}
      {tab === "program" || !canManage ? (
        <div>
          <div className="row between" style={{ alignItems: "baseline", marginBottom: 12 }}>
            <h2 style={{ fontSize: "clamp(20px, 2vw, 26px)" }}>Расписание</h2>
            <span className="muted small">Выберите день — покажем программу</span>
          </div>

          {dates.length > 1 ? (
            <div className="day-tabs" style={{ marginBottom: 18 }}>
              {dates.map((d) => {
                const count = items.filter(
                  (i) => i.type === "activity" && isoDate(i.starts_at) === d,
                ).length;
                return (
                  <button
                    key={d}
                    className={`day-tab${date === d ? " active" : ""}`}
                    onClick={() => changeDate(d)}
                  >
                    {dayTitle(d)}
                    <small>{count} активностей</small>
                  </button>
                );
              })}
            </div>
          ) : null}

          {items.length === 0 ? (
            <EmptyState
              icon="🕗"
              title="Программа ещё не готова"
              text="Организатор пока не добавил активности и план дня."
            />
          ) : (
            <div className="timeline">
              {itemsOfDay.map((item) => (
                <SlotRow
                  key={`${item.type}-${item.id}-${item.starts_at}`}
                  item={item}
                  mine={Boolean(item.id && myIds.has(item.id))}
                />
              ))}
            </div>
          )}
        </div>
      ) : (
        <EventManage
          tab={tab}
          event={event}
          rooms={rooms}
          onRoomsChanged={refreshRooms}
          onEventChanged={async () => {
            const ev = await api.getEvent(eventId, accessToken).catch(() => null);
            if (ev) setEvent(ev);
            await loadAll();
          }}
          onScheduleChanged={() => void loadAll()}
        />
      )}

      {/* 4. Команды участников — если организатор включил. */}
      {event.teams_enabled ? (
        <TeamsPanel eventId={eventId} organizerId={event.organizer_id} />
      ) : null}

      {/* 5. Комментарии — в самом низу страницы. */}
      <Comments eventId={eventId} accessToken={accessToken} />

      {qr ? (
        <QrModal
          title={qr.title}
          subtitle={qr.subtitle}
          onClose={() => setQr(null)}
        />
      ) : null}

      {showPoster ? <PosterModal event={event} onClose={() => setShowPoster(false)} /> : null}
    </div>
  );
}

/** Строка расписания. Карта — одна на мероприятие, у зала только этаж. */
function SlotRow({
  item,
  mine,
}: {
  item: ScheduleItem;
  mine: boolean;
}) {
  const isBlock = item.type === "block";
  const place = (item.place || item.room_name || "").trim();

  return (
    <div className={`slot${isBlock ? " is-block" : ""}`}>
      <div>
        <div className="slot-time">{timeOf(item.starts_at)}</div>
        <div className="tiny faint mono">{timeOf(item.ends_at)}</div>
      </div>

      <div style={{ minWidth: 0 }}>
        <div className="slot-title">{item.title}</div>
        {item.description ? <div className="muted small clamp-2">{item.description}</div> : null}
        <div className="row" style={{ gap: 10, marginTop: 8 }}>
          {isBlock ? (
            <span className="badge">{blockKindLabel(item.kind)}</span>
          ) : (
            <>
              <span className="badge">{durationLabel(item.starts_at, item.ends_at)}</span>
              {place ? (
                <span className="badge">
                  <IconDoor size={11} /> {place}
                </span>
              ) : null}
              {mine ? <span className="badge badge-accent">вы записаны</span> : null}
            </>
          )}
        </div>
        {item.id && !isBlock ? (
          <div style={{ marginTop: 10 }}>
            <Reactions activityId={item.id} />
          </div>
        ) : null}
      </div>

      {!isBlock && item.id ? (
        <div className="slot-actions">
          <span className="tiny faint">
            {mine ? "вы записаны" : "запись — кнопкой выше"}
          </span>
        </div>
      ) : null}
    </div>
  );
}
