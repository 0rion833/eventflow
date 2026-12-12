// Типы, повторяющие схемы бекенда EventFlow (app/schemas/*).
// Все «дополнительные» поля необязательные: бекенд может их не прислать,
// а фронт не должен падать из-за этого.

export type Role = "guest" | "user" | "admin";

export type VenueType = "auditorium" | "conference" | "assembly" | "city";

/** Масштаб мероприятия: лимит участников задаёт сервер. */
export type EventScale = "small" | "large" | "huge";

export const SCALE_LIMITS: Record<EventScale, number> = {
  small: 120,
  large: 500,
  huge: 10000,
};

export const SCALE_NAMES: Record<EventScale, string> = {
  small: "Маленькое",
  large: "Большое",
  huge: "Гигантское",
};

/** Четыре лёгкие реакции — остальной каталог остаётся для комментариев. */
export const REACTION_EMOJI = [
  { char: "🔥", code: "fire", label: "Огонь" },
  { char: "❤️", code: "heart", label: "Сердце" },
  { char: "👍", code: "+1", label: "Лайк" },
  { char: "🎉", code: "tada", label: "Праздник" },
] as const;

/** Лёгкий набор эмодзи для комментариев: только ходовые символы. */
export const LIGHT_EMOJI = ["🔥", "❤️", "👍", "🎉", "😂", "👏", "🚀", "✅"] as const;

/** Коды Fluent-файлов: по ним берём анимированную картинку из /static/vendor/fluent. */
export const LIGHT_EMOJI_CODES: Record<string, string> = {
  "🔥": "fire",
  "❤️": "heart",
  "👍": "+1",
  "🎉": "tada",
  "😂": "joy",
  "👏": "clap",
  "🚀": "rocket",
  "✅": "white_check_mark",
};

export type BlockKind =
  | "registration"
  | "opening"
  | "session"
  | "break"
  | "lunch"
  | "closing"
  | "other";

export interface User {
  id: number;
  public_code?: string | null;
  username: string;
  full_name: string;
  org_name?: string | null;
  email: string;
  role: Role;
  organizer_plus?: boolean;
  avatar_url?: string | null;
  bio?: string | null;
  website?: string | null;
  telegram?: string | null;
  vk?: string | null;
  github?: string | null;
  created_at?: string;
}

/** Публичная карточка автора комментария (без e-mail). */
export interface UserPublic {
  id: number;
  public_code?: string | null;
  username: string;
  full_name: string;
  org_name?: string | null;
  role: Role;
  organizer_plus?: boolean;
  avatar_url?: string | null;
  bio?: string | null;
}

export interface UserProfilePublic extends UserPublic {
  website?: string | null;
  telegram?: string | null;
  vk?: string | null;
  github?: string | null;
  created_at?: string | null;
  events_count: number;
}

export interface ProfileUpdate {
  full_name?: string | null;
  org_name?: string | null;
  avatar_url?: string | null;
  bio?: string | null;
  website?: string | null;
  telegram?: string | null;
  vk?: string | null;
  github?: string | null;
}

export interface Comment {
  id: number;
  event_id: number;
  text: string;
  created_at: string;
  user: UserPublic;
  can_delete: boolean;
}

export interface CommentList {
  event_id: number;
  total: number;
  comments: Comment[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: Role;
  user: User;
}

export interface DayInfo {
  date: string;
  activity_count: number;
  capacity_total: number;
  registered_total: number;
}

export interface EventItem {
  id: number;
  organizer_id: number;
  title: string;
  description?: string | null;
  address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  maps_url?: string | null;
  starts_at: string;
  ends_at: string;
  is_private: boolean;
  is_published: boolean;
  scale?: EventScale;
  scale_name?: string;
  capacity_limit?: number;
  registered_users?: number;
  seats_left?: number;
  limit_reached?: boolean;
  organizer?: UserPublic | null;
  comments_count?: number;
  teams_enabled?: boolean;
  my_role?: string | null;
  days_count: number;
  days: DayInfo[];
}

/** Помощник организатора: manager (программа) или checker (QR-вход). */
export interface EventStaffMember {
  user_id: number;
  email: string;
  username: string;
  full_name: string;
  role: "manager" | "checker" | string;
  role_name: string;
}

export interface TeamMember {
  user_id: number;
  username: string;
  full_name: string;
  role: string;
}

export interface Team {
  id: number;
  event_id: number;
  name: string;
  captain_id: number;
  join_code?: string | null;
  member_count: number;
  members: TeamMember[];
  is_mine: boolean;
  my_role?: string | null;
}

export interface Room {
  id: number;
  event_id: number;
  name: string;
  venue_type: VenueType | string;
  floor?: string | null;
  capacity: number;
}

export interface Activity {
  id: number;
  event_id: number;
  room_id?: number | null;
  room_name?: string | null;
  room_floor?: string | null;
  title: string;
  description?: string | null;
  place?: string | null;
  starts_at: string;
  ends_at: string;
  capacity: number;
  registered_count: number;
  available_seats: number;
  waitlist_count: number;
}

export interface ScheduleItem {
  type: "activity" | "block";
  id?: number;
  title: string;
  kind?: BlockKind | string;
  description?: string | null;
  place?: string | null;
  starts_at: string;
  ends_at: string;
  position?: number;
  room_id?: number | null;
  room_name?: string | null;
  room_floor?: string | null;
  capacity?: number;
  registered_count?: number;
  available_seats?: number;
  waitlist_count?: number;
  address?: string | null;
  maps_url?: string | null;
}

export interface ScheduleResponse {
  event_id: number;
  title: string;
  address?: string | null;
  maps_url?: string | null;
  date?: string | null;
  dates: string[];
  items: ScheduleItem[];
}

export interface CopyDayResult {
  blocks_created: number;
  activities_created: number;
  skipped: { title: string; reason: string }[];
}

export interface IcsImportResult {
  created: number;
  skipped: { title: string; reason: string }[];
  activities: Activity[];
}

export interface Block {
  id: number;
  event_id: number;
  title: string;
  kind: BlockKind | string;
  kind_name: string;
  description?: string | null;
  starts_at: string;
  ends_at: string;
  position: number;
}

export interface EmojiEntry {
  code: string;
  char: string;
  name: string;
  category: string;
  tags: string[];
  featured: boolean;
  animation: string;
  github_style: string;
  svg_url: string;
  static_url?: string | null;
  /** Анимированный PNG Microsoft Fluent (основной вариант отображения). */
  animated_url?: string | null;
}

export interface EmojiCatalog {
  count: number;
  emoji: EmojiEntry[];
  pack_url: string;
  static_base: string;
  vendor: string;
}

export interface ReactionSummary {
  emoji: string;
  code?: string | null;
  name?: string | null;
  count: number;
  mine: boolean;
  animated_url?: string | null;
  svg_url?: string | null;
  static_url?: string | null;
}

export interface Participant {
  id: number;
  username: string;
  full_name: string;
  public_id?: string | null;
  checked_in: boolean;
}

export interface MyScheduleEntry {
  registration_id: number;
  activity: Activity;
  event_title: string;
  event_id: number;
  room_name?: string | null;
  checked_in: boolean;
  status: string;
}

export interface EventInvite {
  event_id: number;
  access_token: string;
  invite_url: string;
}

export interface AnalyticsActivityRow {
  activity_id: number;
  title: string;
  starts_at: string;
  ends_at: string;
  capacity: number;
  registered: number;
  waitlisted: number;
  available_seats: number;
}

export interface AnalyticsRoomRow {
  room_id: number;
  name: string;
  venue_type: string;
  capacity: number;
  activities_count: number;
  registered: number;
  utilization_percent: number;
}

export interface AnalyticsDayRow {
  date: string;
  activities: number;
  capacity: number;
  registered: number;
  waitlisted: number;
  available_seats: number;
}

export interface EventAnalytics {
  event_id: number;
  title: string;
  total_activities: number;
  total_capacity: number;
  total_registered: number;
  total_waitlisted: number;
  occupancy_percent: number;
  activities: AnalyticsActivityRow[];
  rooms: AnalyticsRoomRow[];
  activity_dates: string[];
  days: AnalyticsDayRow[];
}

export interface QrInfo {
  registration_id: number;
  token: string;
  png_url: string;
  svg_url: string;
}

export interface ProfileQrInfo {
  public_code: string;
  payload: string;
  png_url: string;
  svg_url: string;
}

export interface WaitlistResult {
  status: string;
  position: number;
}

export interface RegisterResult {
  status: string;
  activity: Activity;
  registration: {
    id: number;
    activity_id: number;
    user_id: number;
    status: string;
    checked_in_at?: string | null;
  };
}

export interface CheckInResult {
  status: string;
  present: boolean;
  found: boolean;
  registration_id?: number | null;
  activity_ids?: number[];
  user?: {
    id: number;
    public_id: string;
    full_name: string;
    username: string;
    avatar_url?: string | null;
  } | null;
}

// ── ИИ-помощник (чат) ──────────────────────────────────────────────────
// Ответ бекенда: source честно говорит, кто ответил — модель (model) или
// офлайн-режим по данным БД (fallback).
export type ChatSource = "model" | "fallback";

export interface ChatAction {
  kind: "open_event" | "open_program" | "create_event" | "open_schedule" | "open_admin";
  label: string;
  event_id?: number | null;
  url?: string | null;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  source: string;
  created_at: string;
}

export interface ChatReply {
  thread_id?: number | null;
  message?: ChatMessage | null;
  answer: string;
  source: ChatSource;
  actions: ChatAction[];
  role: string;
  model?: string | null;
  elapsed_ms: number;
}

export interface ChatHistory {
  thread_id?: number | null;
  event_id?: number | null;
  messages: ChatMessage[];
  total: number;
}

export interface ChatStatus {
  enabled: boolean;
  model?: string | null;
  mode: ChatSource;
  rate_limit_per_minute: number;
  daily_limit: number;
  role: string;
  suggestions: string[];
}

// ── Геопозиция участников (только по согласию) ─────────────────────────
export interface LocationShareResult {
  event_id: number;
  latitude: number;
  longitude: number;
  accuracy: number | null;
  created_at: string;
  distance_km: number | null;
  event_latitude: number | null;
  event_longitude: number | null;
}

export interface ParticipantLocation {
  user_id: number;
  public_id?: string | null;
  full_name: string;
  username: string;
  latitude: number;
  longitude: number;
  accuracy: number | null;
  created_at: string;
  distance_km: number | null;
}

export interface EventLocations {
  event_id: number;
  latitude: number | null;
  longitude: number | null;
  retention_days: number;
  items: ParticipantLocation[];
}

export interface MyLocation {
  latitude: number;
  longitude: number;
  accuracy: number | null;
  updated_at: string;
}

export interface NearbyEventItem {
  id: number;
  title: string;
  address: string | null;
  starts_at: string;
  ends_at: string;
  url: string;
  distance_km: number;
}

export interface NearbyEvents {
  origin_latitude: number;
  origin_longitude: number;
  items: NearbyEventItem[];
}
