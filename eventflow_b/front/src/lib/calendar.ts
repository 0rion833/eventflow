// Чистые календарные утилиты (без React) — удобно тестировать.

export function pad(n: number): string {
  return n < 10 ? `0${n}` : `${n}`;
}

export function localISO(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

// событие попадает в конкретный календарный день (включительно по датам)
export function dayInRange(startsAt: string, endsAt: string, iso: string): boolean {
  const start = localISO(new Date(startsAt));
  const end = localISO(new Date(endsAt));
  return iso >= start && iso <= end;
}

// сколько записей (событий) выпадает на день
export function countOn(events: { starts_at: string; ends_at: string }[], iso: string): number {
  return events.filter((e) => dayInRange(e.starts_at, e.ends_at, iso)).length;
}

// выборка по названию или адресу
export function filterEvents<T extends { title: string; address?: string | null }>(
  events: T[],
  query: string,
): T[] {
  const q = query.trim().toLowerCase();
  if (!q) return events;
  return events.filter(
    (e) =>
      e.title.toLowerCase().includes(q) || (e.address || "").toLowerCase().includes(q),
  );
}

// сетка месяца (даты или null): понедельник слева
export function monthGrid(cursor: Date): (Date | null)[] {
  const y = cursor.getFullYear();
  const m = cursor.getMonth();
  const first = new Date(y, m, 1);
  const startOffset = (first.getDay() + 6) % 7;
  const daysInMonth = new Date(y, m + 1, 0).getDate();
  const cells: (Date | null)[] = [];
  for (let i = 0; i < startOffset; i++) cells.push(null);
  for (let d = 1; d <= daysInMonth; d++) cells.push(new Date(y, m, d));
  return cells;
}