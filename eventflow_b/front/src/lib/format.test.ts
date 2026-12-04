// Тесты чистых функций форматирования и справочников.
import { describe, expect, it } from "vitest";
import {
  BLOCK_KIND_LABELS,
  LOCKED_BLOCK_KINDS,
  blockKindLabel,
  dateOf,
  dateRange,
  dayTitle,
  durationLabel,
  fromInputValue,
  isoDate,
  percentLabel,
  plural,
  seatsLabel,
  timeOf,
  toInputValue,
  venueLabel,
  venueLimit,
} from "./format";

describe("время и даты", () => {
  it("timeOf выводит ЧЧ:ММ с ведущим нулём", () => {
    expect(timeOf("2026-12-01T09:05:00")).toBe("09:05");
    expect(timeOf("2026-12-01T18:00:00")).toBe("18:00");
  });

  it("isoDate отдаёт дату в формате ГГГГ-ММ-ДД", () => {
    expect(isoDate("2026-12-01T09:05:00")).toBe("2026-12-01");
  });

  it("dateOf печатает дату по-русски", () => {
    expect(dateOf("2026-01-09T10:00:00")).toBe("09.01.2026");
  });

  it("dayTitle содержит число и месяц", () => {
    const title = dayTitle("2026-12-01");
    expect(title).toContain("1");
    expect(title.toLowerCase()).toContain("дек");
  });

  it("dateRange склеивает диапазон и год", () => {
    const one = dateRange("2026-12-01T10:00:00", "2026-12-01T18:00:00");
    expect(one).toContain("2026");
    const many = dateRange("2026-12-01T10:00:00", "2026-12-03T18:00:00");
    expect(many).toContain("—");
    expect(many).toContain("2026");
  });

  it("durationLabel считает часы и минуты", () => {
    expect(durationLabel("2026-12-01T10:00:00", "2026-12-01T11:30:00")).toBe("1 ч 30 мин");
    expect(durationLabel("2026-12-01T10:00:00", "2026-12-01T12:00:00")).toBe("2 ч");
    expect(durationLabel("2026-12-01T10:00:00", "2026-12-01T10:45:00")).toBe("45 мин");
  });

  it("toInputValue / fromInputValue сохраняют время", () => {
    expect(toInputValue("2026-12-01T10:30:00")).toBe("2026-12-01T10:30");
    expect(fromInputValue("2026-12-01T10:30")).toBe("2026-12-01T10:30:00");
    expect(fromInputValue("2026-12-01T10:30:15")).toBe("2026-12-01T10:30:15");
  });
});

describe("склонения и подписи", () => {
  it("plural выбирает форму по числу", () => {
    expect(plural(1, "место", "места", "мест")).toBe("место");
    expect(plural(3, "место", "места", "мест")).toBe("места");
    expect(plural(5, "место", "места", "мест")).toBe("мест");
    expect(plural(21, "место", "места", "мест")).toBe("место");
    expect(plural(111, "место", "места", "мест")).toBe("мест");
  });

  it("seatsLabel склоняет «место»", () => {
    expect(seatsLabel(1)).toBe("1 место");
    expect(seatsLabel(4)).toBe("4 места");
    expect(seatsLabel(12)).toBe("12 мест");
  });

  it("percentLabel округляет до одного знака", () => {
    expect(percentLabel(66.666)).toBe("66.7%");
    expect(percentLabel(100)).toBe("100%");
    expect(percentLabel(0)).toBe("0%");
  });
});

describe("справочники залов и блоков", () => {
  it("venueLimit не выходит за лимиты типов", () => {
    expect(venueLimit("auditorium")).toBe(100);
    expect(venueLimit("conference")).toBe(150);
    expect(venueLimit("assembly")).toBe(150);
    expect(venueLimit("city")).toBe(10000);
    expect(venueLimit("unknown")).toBe(100);
    expect(venueLimit(undefined)).toBe(100);
  });

  it("venueLabel знает названия площадок", () => {
    expect(venueLabel("conference")).toBe("Конференц-зал");
    expect(venueLabel("city")).toBe("Городская площадка");
  });

  it("blockKindLabel переводит тип блока", () => {
    expect(blockKindLabel("lunch")).toBe("Обед");
    expect(blockKindLabel("closing")).toBe("Закрытие");
    expect(blockKindLabel("nonsense")).toBe("Другое");
    expect(Object.keys(BLOCK_KIND_LABELS)).toHaveLength(7);
  });

  it("из перерыва/обеда/регистрации активность не создаётся", () => {
    expect(LOCKED_BLOCK_KINDS.has("lunch")).toBe(true);
    expect(LOCKED_BLOCK_KINDS.has("break")).toBe(true);
    expect(LOCKED_BLOCK_KINDS.has("registration")).toBe(true);
    expect(LOCKED_BLOCK_KINDS.has("session")).toBe(false);
  });
});
