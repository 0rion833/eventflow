import { describe, expect, it } from "vitest";
import {
  countOn,
  dayInRange,
  filterEvents,
  localISO,
  monthGrid,
  pad,
} from "../lib/calendar";

describe("calendar helpers", () => {
  it("pad добавляет ведущий ноль", () => {
    expect(pad(3)).toBe("03");
    expect(pad(12)).toBe("12");
  });

  it("localISO форматирует дату в ГГГГ-ММ-ДД", () => {
    expect(localISO(new Date(2026, 11, 1))).toBe("2026-12-01");
  });

  it("dayInRange: событие попадает в свой день, но не в соседние", () => {
    const s = "2026-12-01T09:00:00";
    const e = "2026-12-03T18:00:00";
    expect(dayInRange(s, e, "2026-12-01")).toBe(true);
    expect(dayInRange(s, e, "2026-12-02")).toBe(true);
    expect(dayInRange(s, e, "2026-12-03")).toBe(true);
    expect(dayInRange(s, e, "2026-11-30")).toBe(false);
    expect(dayInRange(s, e, "2026-12-04")).toBe(false);
  });

  it("countOn считает события на конкретный день", () => {
    const events = [
      { starts_at: "2026-12-01T09:00:00", ends_at: "2026-12-03T18:00:00" },
      { starts_at: "2026-12-01T10:00:00", ends_at: "2026-12-01T11:00:00" },
      { starts_at: "2026-12-05T09:00:00", ends_at: "2026-12-05T10:00:00" },
    ];
    expect(countOn(events, "2026-12-01")).toBe(2);
    expect(countOn(events, "2026-12-02")).toBe(1);
    expect(countOn(events, "2026-12-05")).toBe(1);
    expect(countOn(events, "2026-12-20")).toBe(0);
  });

  it("filterEvents: поиск по названию и адресу, регистронезависимо", () => {
    const events = [
      { title: "Хакатон 2026", address: "Москва, ул. Ленина" },
      { title: "Воркшоп по React", address: "Зал А-101" },
      { title: "Обед", address: null },
    ];
    expect(filterEvents(events, "хакатон")).toHaveLength(1);
    expect(filterEvents(events, "зал а-101")).toHaveLength(1);
    expect(filterEvents(events, "React")).toHaveLength(1);
    expect(filterEvents(events, "несуществующее")).toHaveLength(0);
    expect(filterEvents(events, "")).toHaveLength(3);
  });

  it("monthGrid: понедельник слева, верное число дней и предзаполнение", () => {
    // декабрь 2026: 1-е выпадает на вторник, 31 день, перед ним 1 пустая ячейка
    const grid = monthGrid(new Date(2026, 11, 1));
    const empty = grid.filter((c) => c === null).length;
    const days = grid.filter((c) => c !== null).length;
    expect(empty).toBe(1);
    expect(days).toBe(31);
    expect(grid[1]).toEqual(new Date(2026, 11, 1)); // первый реальный день — вторая ячейка
  });
});