// Форматирование дат и чисел.
//
// Бекенд присылает «наивное» UTC-время без суффикса зоны (2026-12-01T10:00:00).
// Фронт трактует его как настенное время мероприятия и показывает как есть —
// так расписание, которое организатор ввёл в форме, выглядит ровно так же.

export function parseNaive(iso: string): Date {
  // Строка без зоны трактуется браузером как локальное время — так и надо.
  return new Date(iso);
}

const pad = (n: number) => String(n).padStart(2, "0");

export function timeOf(iso: string): string {
  const d = parseNaive(iso);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function dateOf(iso: string): string {
  const d = parseNaive(iso);
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
}

export function isoDate(iso: string): string {
  const d = parseNaive(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function weekdayShort(iso: string): string {
  const d = parseNaive(iso);
  return d.toLocaleDateString("ru-RU", { weekday: "short" }).replace(".", "");
}

export function weekdayLong(iso: string): string {
  const d = parseNaive(iso);
  return d.toLocaleDateString("ru-RU", { weekday: "long" });
}

export function monthShort(iso: string): string {
  const d = parseNaive(iso);
  return d.toLocaleDateString("ru-RU", { month: "short" }).replace(".", "");
}

/** «1 декабря, пн» — компактный заголовок дня. */
export function dayTitle(dateStr: string): string {
  const d = parseNaive(`${dateStr}T00:00:00`);
  return `${d.getDate()} ${d.toLocaleDateString("ru-RU", { month: "long" })}, ${weekdayShort(
    `${dateStr}T00:00:00`,
  )}`;
}

/** «1–3 декабря 2026» или «1 дек 2026». */
export function dateRange(startIso: string, endIso?: string): string {
  const s = parseNaive(startIso);
  const start = `${s.getDate()} ${monthShort(startIso)}`;
  if (!endIso) return `${start} ${s.getFullYear()}`;
  const e = parseNaive(endIso);
  const sameYear = s.getFullYear() === e.getFullYear();
  const tail = `${e.getDate()} ${monthShort(endIso)}${sameYear ? "" : ` ${e.getFullYear()}`}`;
  if (isoDate(startIso) === isoDate(endIso)) return `${start} ${s.getFullYear()}`;
  return `${start} — ${tail}${sameYear ? ` ${s.getFullYear()}` : ""}`;
}

export function durationLabel(startIso: string, endIso: string): string {
  const ms = parseNaive(endIso).getTime() - parseNaive(startIso).getTime();
  const minutes = Math.max(0, Math.round(ms / 60000));
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} мин`;
  if (m === 0) return `${h} ч`;
  return `${h} ч ${m} мин`;
}

/** Значение для <input type="datetime-local">. */
export function toInputValue(iso?: string | null): string {
  if (!iso) return "";
  return iso.slice(0, 16);
}

/** Значение из <input type="datetime-local"> в ISO без зоны (как хранит бекенд). */
export function fromInputValue(value: string): string {
  return value.length === 16 ? `${value}:00` : value;
}

export function plural(n: number, one: string, few: string, many: string): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

export function seatsLabel(n: number): string {
  return `${n} ${plural(n, "место", "места", "мест")}`;
}

export function peopleLabel(n: number): string {
  return `${n} ${plural(n, "участник", "участника", "участников")}`;
}

export function percentLabel(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  return `${rounded}%`;
}

export const VENUE_TYPES: { value: string; label: string; limit: number }[] = [
  { value: "auditorium", label: "Аудитория", limit: 100 },
  { value: "conference", label: "Конференц-зал", limit: 150 },
  { value: "assembly", label: "Актовый зал", limit: 150 },
  { value: "city", label: "Городская площадка", limit: 10000 },
];

export function venueLabel(type?: string | null): string {
  return VENUE_TYPES.find((v) => v.value === type)?.label ?? "Площадка";
}

export function venueLimit(type?: string | null): number {
  return VENUE_TYPES.find((v) => v.value === type)?.limit ?? 100;
}

export const BLOCK_KIND_LABELS: Record<string, string> = {
  registration: "Регистрация",
  opening: "Открытие",
  session: "Сессия",
  break: "Перерыв",
  lunch: "Обед",
  closing: "Закрытие",
  other: "Другое",
};

export function blockKindLabel(kind?: string | null): string {
  return (kind && BLOCK_KIND_LABELS[kind]) || "Другое";
}

/** Блоки-каркас, из которых нельзя сделать активность (логика бекенда). */
export const LOCKED_BLOCK_KINDS = new Set(["lunch", "break", "registration"]);
