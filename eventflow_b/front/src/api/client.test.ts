// Тесты API-клиента: проверяем, что фронт зовёт бекенд ровно так, как тот ждёт.
// fetch подменяется заглушкой, реальных запросов нет.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, setToken } from "./client";

type Call = { url: string; init: RequestInit };

function jsonResponse(body: unknown, status = 200) {
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: {
      get: (key: string) =>
        key.toLowerCase() === "content-type" ? "application/json" : null,
    },
    json: async () => body,
  } as unknown as Response;
}

let calls: Call[] = [];

beforeEach(() => {
  calls = [];
  setToken("test-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return jsonResponse({});
    }),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  setToken(null);
});

const last = () => calls[calls.length - 1];

describe("контракт запросов", () => {
  it("PATCH зала уходит query-параметрами, как ждёт FastAPI", async () => {
    await api.updateRoom(5, 7, { name: "Зал А", capacity: 50 });
    const { url, init } = last();
    expect(url).toBe("/api/v1/events/5/rooms/7?name=%D0%97%D0%B0%D0%BB+%D0%90&capacity=50");
    expect(init.method).toBe("PATCH");
  });

  it("перенос активности — room_id/time в query", async () => {
    await api.moveActivity(5, 9, {
      room_id: 3,
      starts_at: "2026-12-01T10:00:00",
      ends_at: "2026-12-01T11:00:00",
    });
    const { url, init } = last();
    expect(url).toContain("/api/v1/events/5/activities/9/move?");
    expect(url).toContain("room_id=3");
    expect(url).toContain("starts_at=2026-12-01T10%3A00%3A00");
    expect(init.method).toBe("POST");
  });

  it("check-in передаёт токен и кодирует спецсимволы", async () => {
    await api.checkIn(9, "ef.42.a+b/c=");
    const { url, init } = last();
    expect(url).toBe("/api/v1/activities/9/check-in?token=ef.42.a%2Bb%2Fc%3D");
    expect(init.method).toBe("POST");
  });

  it("пресет дня — POST с датой", async () => {
    await api.applyPreset(2, "2026-12-01");
    expect(last().url).toBe("/api/v1/events/2/blocks/preset?date=2026-12-01");
  });

  it("блок превращается в активность через query", async () => {
    await api.blockToActivity(2, 11, { room_id: 4, capacity: 80 });
    expect(last().url).toBe("/api/v1/events/2/blocks/11/activity?room_id=4&capacity=80");
  });

  it("запись, очередь и отмена — отдельные ручки", async () => {
    await api.registerOn(9);
    expect(last().url).toBe("/api/v1/activities/9/registrations");
    expect(last().init.method).toBe("POST");

    await api.joinWaitlist(9);
    expect(last().url).toBe("/api/v1/activities/9/waitlist");

    await api.cancelRegistration(9);
    expect(last().url).toBe("/api/v1/activities/9/registrations/me");
    expect(last().init.method).toBe("DELETE");

    await api.leaveWaitlist(9);
    expect(last().url).toBe("/api/v1/activities/9/waitlist/me");
  });

  it("список мероприятий поддерживает пагинацию", async () => {
    await api.listEvents({ limit: 10, offset: 20 });
    expect(last().url).toBe("/api/v1/events?limit=10&offset=20");
    await api.listEvents();
    expect(last().url).toBe("/api/v1/events");
  });

  it("расписание приватного события передаёт access_token заголовком", async () => {
    await api.schedule(2, "2026-12-01", "abc");
    const { url, init } = last();
    // Токен приглашения идёт заголовком X-Access-Token, а не query: query попал бы
    // в историю браузера и логи прокси.
    expect(url).toBe("/api/v1/events/2/schedule?date=2026-12-01");
    expect((init.headers as Record<string, string>)["X-Access-Token"]).toBe("abc");
  });

  it("токен подставляется в Authorization", async () => {
    await api.me();
    const headers = last().init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer test-token");
  });

  it("ошибку бекенда отдаём с текстом detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ detail: "Нет свободных мест" }, 409)),
    );
    await expect(api.registerOn(9)).rejects.toBeInstanceOf(ApiError);
    await expect(api.registerOn(9)).rejects.toThrow("Нет свободных мест");
  });

  it("422 с массивом превращаем в читабельный текст", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ detail: [{ loc: ["body", "title"], msg: "слишком короткое" }] }, 422),
      ),
    );
    await expect(api.createEvent({ title: "x", starts_at: "", ends_at: "" })).rejects.toThrow(
      "title: слишком короткое",
    );
  });
});
