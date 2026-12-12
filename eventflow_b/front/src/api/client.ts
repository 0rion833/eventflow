// Единая точка доступа к бекенду EventFlow (FastAPI, /api/v1).
// Токен лежит в localStorage, каждая ошибка приходит как ApiError с текстом
// из `detail` — этот текст показывается пользователю как есть.

import type {
  Activity,
  AnalyticsActivityRow,
  Block,
  BlockKind,
  ChatHistory,
  ChatReply,
  ChatStatus,
  CheckInResult,
  Comment,
  CommentList,
  EmojiCatalog,
  EventAnalytics,
  EventInvite,
  EventLocations,
  EventStaffMember,
  CopyDayResult,
  EventItem,
  EventScale,
  IcsImportResult,
  LocationShareResult,
  MyLocation,
  MyScheduleEntry,
  NearbyEvents,
  Participant,
  ProfileQrInfo,
  ProfileUpdate,
  QrInfo,
  ReactionSummary,
  RegisterResult,
  Room,
  ScheduleResponse,
  Team,
  TokenResponse,
  User,
  UserProfilePublic,
  VenueType,
  WaitlistResult,
} from "./types";

export type { TokenResponse };

const BASE = "/api/v1";

let _token: string | null = null;

// Глобальный обработчик 401 (истёкший/недействительный токен). Подписывает
// AuthContext, чтобы разлогинивать пользователя, когда ЛЮБОЙ запрос (не только
// me()) вернул 401. Иначе человек «застревает» в сессии с мёртвым токеном.
let _onUnauthorized: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null) {
  _onUnauthorized = handler;
}

// localStorage есть не всегда (SSR, тесты, приватный режим) — токен живёт
// в памяти процесса и дублируется в хранилище, если оно доступно.
function storage(): Storage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

export function setToken(t: string | null) {
  _token = t;
  const store = storage();
  if (!store) return;
  try {
    if (t) store.setItem("ef_token", t);
    else store.removeItem("ef_token");
  } catch {
    /* хранилище переполнено или запрещено — остаёмся с токеном в памяти */
  }
}

export function getToken(): string | null {
  if (_token) return _token;
  try {
    return storage()?.getItem("ef_token") ?? null;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(),
    ...((options.headers as Record<string, string>) ?? {}),
  };

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, "Бекенд недоступен. Проверьте, запущен ли сервер на /api/v1.");
  }

  if (res.status === 204) return undefined as T;

  const isJson = res.headers.get("content-type")?.includes("application/json");
  const body = isJson ? await res.json().catch(() => null) : null;

  if (!res.ok) {
    let detail = body?.detail;
    // Pydantic-ошибки 422 приходят массивом — собираем читабельный текст.
    if (Array.isArray(detail)) {
      detail = detail
        .map((d: { loc?: (string | number)[]; msg?: string }) => {
          const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "";
          return field ? `${field}: ${d.msg}` : d.msg;
        })
        .join("; ");
    }
    if (res.status === 401) {
      _onUnauthorized?.();
    }
    throw new ApiError(res.status, detail || `Ошибка ${res.status}`);
  }
  return body as T;
}

/** Скачать защищённый файл (CSV/PNG) с токеном и отдать blob-URL. */
async function requestBlob(path: string): Promise<Blob> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { headers: authHeaders() });
  } catch {
    throw new ApiError(0, "Бекенд недоступен. Проверьте, запущен ли сервер на /api/v1.");
  }
  if (!res.ok) {
    let detail = `Ошибка ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* не JSON — оставляем статус */
    }
    if (res.status === 401) {
      _onUnauthorized?.();
    }
    throw new ApiError(res.status, detail);
  }
  return res.blob();
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function qs(params: Record<string, string | number | boolean | null | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    search.set(key, String(value));
  }
  const s = search.toString();
  return s ? `?${s}` : "";
}

const post = (path: string, data?: unknown) =>
  request(path, {
    method: "POST",
    body: data === undefined ? undefined : JSON.stringify(data),
  });

const patch = (path: string, data?: unknown) =>
  request(path, {
    method: "PATCH",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
const put = (path: string, data?: unknown) =>
  request(path, {
    method: "PUT",
    body: data === undefined ? undefined : JSON.stringify(data),
  });
const del = (path: string) => request<void>(path, { method: "DELETE" });

export const api = {
  // ── Аутентификация ────────────────────────────────────────────────────
  registerParticipant: (d: {
    username: string;
    email: string;
    full_name: string;
    password: string;
  }): Promise<TokenResponse> => post("/auth/register/participant", d) as Promise<TokenResponse>,
  registerOrganizer: (d: {
    org_name: string;
    email: string;
    password: string;
    invite_code?: string;
  }): Promise<TokenResponse> => post("/auth/register/organizer", d) as Promise<TokenResponse>,
  login: (d: { email: string; password: string }): Promise<TokenResponse> =>
    post("/auth/login", d) as Promise<TokenResponse>,
  me: () => request<User>("/auth/me"),
  updateProfile: (d: ProfileUpdate): Promise<User> => patch("/auth/me", d) as Promise<User>,
  uploadAvatar: (data: string): Promise<User> =>
    post("/auth/me/avatar", { data }) as Promise<User>,
  publicProfile: (publicCode: string) =>
    request<UserProfilePublic>(`/users/${encodeURIComponent(publicCode)}`),
  profileQr: () => request<ProfileQrInfo>("/auth/me/qr"),
  profileQrImage: async () => requestBlob("/auth/me/qr.png"),
  profileQrSvg: () => requestBlob("/auth/me/qr.svg").then((b) => URL.createObjectURL(b)),
  siteLink: () => request<{ url: string }>("/site/link"),

  // ── Мероприятия ───────────────────────────────────────────────────────
  listEvents: (params: { limit?: number; offset?: number } = {}) =>
    request<EventItem[]>(`/events${qs(params)}`),
  myEvents: (params: { limit?: number; offset?: number } = {}) =>
    request<EventItem[]>(`/events/mine${qs(params)}`),
  getEvent: (id: number, accessToken?: string) =>
    request<EventItem>(`/events/${id}`, {
      headers: accessToken ? { "X-Access-Token": accessToken } : {},
    }),
  createEvent: (d: {
    title: string;
    description?: string | null;
    address?: string | null;
    latitude?: number | null;
    longitude?: number | null;
    starts_at: string;
    ends_at: string;
    is_private?: boolean;
    is_published?: boolean;
    scale?: EventScale;
  }): Promise<EventItem> => post("/events", d) as Promise<EventItem>,
  updateEvent: (id: number, d: Record<string, unknown>): Promise<EventItem> =>
    patch(`/events/${id}`, d) as Promise<EventItem>,
  deleteEvent: (id: number) => del(`/events/${id}`),
  invite: (id: number) => request<EventInvite>(`/events/${id}/invite`),
  schedule: (id: number, date?: string, accessToken?: string) =>
    request<ScheduleResponse>(`/events/${id}/schedule${qs({ date })}`, {
      headers: accessToken ? { "X-Access-Token": accessToken } : {},
    }),

  // ── Команда мероприятия ───────────────────────────────────────────────
  staff: (eventId: number) => request<EventStaffMember[]>(`/events/${eventId}/staff`),
  addStaff: (eventId: number, d: { email: string; role: string }) =>
    post(`/events/${eventId}/staff`, d) as Promise<EventStaffMember>,
  updateStaff: (eventId: number, userId: number, role: string) =>
    patch(`/events/${eventId}/staff/${userId}`, { role }) as Promise<EventStaffMember>,
  removeStaff: (eventId: number, userId: number) =>
    del(`/events/${eventId}/staff/${userId}`),

  // ── Команды участников ────────────────────────────────────────────────
  teams: (eventId: number) => request<Team[]>(`/events/${eventId}/teams`),
  createTeam: (eventId: number, name: string) =>
    post(`/events/${eventId}/teams`, { name }) as Promise<Team>,
  joinTeam: (eventId: number, code: string) =>
    post(`/events/${eventId}/teams/join`, { code }) as Promise<Team>,
  leaveTeam: (eventId: number, teamId: number) =>
    del(`/events/${eventId}/teams/${teamId}/membership`),

  // ── CSV-выгрузки (Excel) ──────────────────────────────────────────────
  downloadParticipantsCsv: async (eventId: number) => {
    const blob = await requestBlob(`/events/${eventId}/participants.csv`);
    saveBlob(blob, `event-${eventId}-participants.csv`);
  },
  downloadScheduleCsv: async (eventId: number) => {
    const blob = await requestBlob(`/events/${eventId}/schedule.csv`);
    saveBlob(blob, `event-${eventId}-schedule.csv`);
  },

  // ── Залы ──────────────────────────────────────────────────────────────
  rooms: (eventId: number) => request<Room[]>(`/events/${eventId}/rooms`),
  createRoom: (
    eventId: number,
    d: { name: string; venue_type: VenueType; floor?: string | null; capacity?: number | null },
  ): Promise<Room> => post(`/events/${eventId}/rooms`, d) as Promise<Room>,
  updateRoom: (
    eventId: number,
    roomId: number,
    d: { name?: string; capacity?: number; floor?: string },
  ) => patch(`/events/${eventId}/rooms/${roomId}${qs(d)}`) as Promise<Room>,
  deleteRoom: (eventId: number, roomId: number) =>
    del(`/events/${eventId}/rooms/${roomId}`),

  // ── Активности ────────────────────────────────────────────────────────
  activities: (eventId: number) => request<Activity[]>(`/events/${eventId}/activities`),
  createActivity: (
    eventId: number,
    d: {
      room_id?: number | null;
      title: string;
      description?: string | null;
      place?: string | null;
      starts_at: string;
      ends_at: string;
      capacity?: number;
    },
  ): Promise<Activity> => post(`/events/${eventId}/activities`, d) as Promise<Activity>,
  moveActivity: (
    eventId: number,
    activityId: number,
    d: { room_id?: number | null; place?: string | null; starts_at?: string; ends_at?: string },
  ): Promise<Activity> => {
    const parts: string[] = [];
    if (d.room_id != null) parts.push(`room_id=${d.room_id}`);
    if (typeof d.place === "string") parts.push(`place=${encodeURIComponent(d.place)}`);
    if (d.starts_at) parts.push(`starts_at=${encodeURIComponent(d.starts_at)}`);
    if (d.ends_at) parts.push(`ends_at=${encodeURIComponent(d.ends_at)}`);
    const s = parts.length ? `?${parts.join("&")}` : "";
    return post(`/events/${eventId}/activities/${activityId}/move${s}`) as Promise<Activity>;
  },
  importIcs: (eventId: number, ics: string) =>
    post(`/events/${eventId}/import/ics`, { ics }) as Promise<IcsImportResult>,
  updateActivity: (
    eventId: number,
    activityId: number,
    d: { title?: string; description?: string | null; place?: string | null; capacity?: number },
  ): Promise<Activity> =>
    patch(`/events/${eventId}/activities/${activityId}`, d) as Promise<Activity>,
  deleteActivity: (eventId: number, activityId: number) =>
    del(`/events/${eventId}/activities/${activityId}`),
  copyDay: (eventId: number, d: { from_date: string; to_date: string }) =>
    post(`/events/${eventId}/schedule/copy`, d) as Promise<CopyDayResult>,

  // ── План дня (блоки) ──────────────────────────────────────────────────
  blocks: (eventId: number, date?: string) =>
    request<Block[]>(`/events/${eventId}/blocks${qs({ date })}`),
  createBlock: (
    eventId: number,
    d: {
      title: string;
      kind: BlockKind;
      description?: string | null;
      starts_at: string;
      ends_at: string;
      position?: number;
    },
  ): Promise<Block> => post(`/events/${eventId}/blocks`, d) as Promise<Block>,
  updateBlock: (eventId: number, blockId: number, d: Record<string, unknown>): Promise<Block> =>
    patch(`/events/${eventId}/blocks/${blockId}`, d) as Promise<Block>,
  deleteBlock: (eventId: number, blockId: number) =>
    del(`/events/${eventId}/blocks/${blockId}`),
  applyPreset: (eventId: number, date: string) =>
    post(`/events/${eventId}/blocks/preset${qs({ date })}`) as Promise<Block[]>,
  blockToActivity: (
    eventId: number,
    blockId: number,
    d: { room_id?: number | null; capacity?: number | null; place?: string | null },
  ): Promise<Activity> =>
    post(`/events/${eventId}/blocks/${blockId}/activity${qs(d)}`) as Promise<Activity>,

  // ── Записи, лист ожидания, QR ─────────────────────────────────────────
  mySchedule: () => request<MyScheduleEntry[]>(`/users/me/schedule`),
  registerOn: (activityId: number) =>
    post(`/activities/${activityId}/registrations`) as Promise<RegisterResult>,
  cancelRegistration: (activityId: number) =>
    del(`/activities/${activityId}/registrations/me`),
  joinWaitlist: (activityId: number) =>
    post(`/activities/${activityId}/waitlist`) as Promise<WaitlistResult>,
  leaveWaitlist: (activityId: number) => del(`/activities/${activityId}/waitlist/me`),

  myQr: (activityId: number) =>
    request<QrInfo>(`/activities/${activityId}/registrations/me/qr`),
  // QR-картинка требует заголовок Authorization: <img src> его не отправляет,
  // поэтому скачиваем картинку с токеном и показываем через blob-URL.
  // SVG — основной вариант: масштабируется без размытия, в отличие от PNG.
  qrSvg: (activityId: number) =>
    requestBlob(`/activities/${activityId}/registrations/me/qr.svg`).then((b) =>
      URL.createObjectURL(b),
    ),
  qrImage: (activityId: number) =>
    requestBlob(`/activities/${activityId}/registrations/me/qr.png`).then((b) =>
      URL.createObjectURL(b),
    ),
  checkIn: (activityId: number, token: string) =>
    post(`/activities/${activityId}/check-in${qs({ token })}`) as Promise<CheckInResult>,
  eventCheckIn: (eventId: number, token: string) =>
    post(`/events/${eventId}/check-in${qs({ token })}`) as Promise<CheckInResult>,
  participants: (activityId: number) =>
    request<Participant[]>(`/activities/${activityId}/registrations`),

  // ── Геопозиция (только по кнопке пользователя, с согласием) ───────────
  shareLocation: (
    eventId: number,
    latitude: number,
    longitude: number,
    accuracy?: number | null,
  ) =>
    post(`/events/${eventId}/location`, {
      latitude,
      longitude,
      accuracy: accuracy ?? null,
    }) as Promise<LocationShareResult>,
  deleteMyLocation: (eventId: number) => del(`/events/${eventId}/location`),
  eventLocations: (eventId: number) =>
    request<EventLocations>(`/events/${eventId}/locations`),

  // «Моя геопозиция» для рекомендаций: хранится отдельно, организаторам не видна.
  saveMyLocation: (latitude: number, longitude: number, accuracy?: number | null) =>
    put("/users/me/location", {
      latitude,
      longitude,
      accuracy: accuracy ?? null,
    }) as Promise<MyLocation>,
  myLocation: () => request<MyLocation>("/users/me/location"),
  forgetMyLocation: () => del("/users/me/location"),
  nearbyEvents: (limit = 10) => request<NearbyEvents>(`/events/nearby${qs({ limit })}`),

  // ── Комментарии под мероприятием ──────────────────────────────────────
  comments: (
    eventId: number,
    params: { access_token?: string; limit?: number; offset?: number } = {},
  ) => {
    const { access_token, ...rest } = params;
    return request<CommentList>(`/events/${eventId}/comments${qs(rest)}`, {
      headers: access_token ? { "X-Access-Token": access_token } : {},
    });
  },
  addComment: (eventId: number, text: string, accessToken?: string) =>
    request<Comment>(`/events/${eventId}/comments`, {
      method: "POST",
      headers: accessToken ? { "X-Access-Token": accessToken } : {},
      body: JSON.stringify({ text }),
    }),
  deleteComment: (eventId: number, commentId: number, accessToken?: string) =>
    request<void>(`/events/${eventId}/comments/${commentId}`, {
      method: "DELETE",
      headers: accessToken ? { "X-Access-Token": accessToken } : {},
    }),

  // ── Реакции и эмодзи ──────────────────────────────────────────────────
  emoji: () => request<EmojiCatalog>(`/emoji`),
  reactions: (activityId: number, accessToken?: string) =>
    request<{ activity_id: number; reactions: ReactionSummary[] }>(
      `/activities/${activityId}/reactions`,
      { headers: accessToken ? { "X-Access-Token": accessToken } : {} },
    ),
  addReaction: (activityId: number, emoji: string, accessToken?: string) =>
    request<{ activity_id: number; reactions: ReactionSummary[] }>(
      `/activities/${activityId}/reactions${qs({ emoji })}`,
      {
        method: "POST",
        headers: accessToken ? { "X-Access-Token": accessToken } : {},
      },
    ),
  removeReaction: (activityId: number, emoji: string, accessToken?: string) =>
    request<void>(`/activities/${activityId}/reactions${qs({ emoji })}`, {
      method: "DELETE",
      headers: accessToken ? { "X-Access-Token": accessToken } : {},
    }),

  // ── Аналитика ─────────────────────────────────────────────────────────
  analytics: (eventId: number) => request<EventAnalytics>(`/events/${eventId}/analytics`),

  // ── ИИ-помощник ───────────────────────────────────────────────────────
  chatStatus: () => request<ChatStatus>("/chat/status"),
  chatHistory: (eventId?: number | null) =>
    request<ChatHistory>(`/chat/history${qs({ event_id: eventId ?? undefined })}`),
  chatAsk: (message: string, eventId?: number | null, save = true) =>
    post("/chat/ask", { message, event_id: eventId ?? null, save }) as Promise<ChatReply>,
  clearChatHistory: (eventId?: number | null) =>
    request<void>(`/chat/history${qs({ event_id: eventId ?? undefined })}`, {
      method: "DELETE",
    }),

  // ── Служебное ─────────────────────────────────────────────────────────
  health: () => request<{ status: string; app: string; version: string }>("/health"),
};

export type { AnalyticsActivityRow };

export function publicCode(user?: User | null) {
  return user?.public_code || (user ? `ID-${user.id}` : "");
}

