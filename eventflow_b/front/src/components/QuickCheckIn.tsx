// Быстрый QR-вход: код из QR проверяется вручную.
// Камеру на сайте убрали: без HTTPS браузер не даёт live-видео, а фото-режим путал.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { CheckInResult } from "../api/types";
import { useToast } from "../state/ToastContext";
import { IconCheck, IconQr, IconX } from "./Icons";

export function QuickCheckIn({
  eventId,
  compact = false,
  initialToken,
}: {
  eventId: number;
  compact?: boolean;
  initialToken?: string;
}) {
  const toast = useToast();
  const [token, setToken] = useState(initialToken ?? "");
  const [result, setResult] = useState<CheckInResult | null>(null);
  const [busy, setBusy] = useState(false);
  const autoRef = useRef(false);
  const busyRef = useRef(false);

  const check = useCallback(
    async (raw: string) => {
      const value = raw.trim();
      if (!value) return;
      // Гонка: повторное нажатие Enter/кнопки пока идёт запрос шлёт второй
      // параллельный check-in. Пропускаем до завершения текущего.
      if (busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      try {
        const res = await api.eventCheckIn(eventId, value);
        setResult(res);
        setToken("");
        if (res.present) toast.success(`${res.user?.full_name || "Участник"} — ЕСТЬ`);
        else toast.push(res.status, "info");
      } catch (err) {
        setResult(null);
        toast.error(err instanceof Error ? err.message : "Токен не подошёл");
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [eventId, toast],
  );

  useEffect(() => {
    if (autoRef.current || !initialToken) return;
    autoRef.current = true;
    void check(initialToken);
  }, [initialToken, check]);

  const state = result ? (result.present ? "yes" : "no") : "idle";

  return (
    <div className={`quick-checkin${compact ? " compact" : ""}`}>
      <div className="row between" style={{ marginBottom: 12 }}>
        <div>
          <div className="eyebrow">QR-вход</div>
          <h3 style={{ fontSize: 18 }}>Проверка кода</h3>
        </div>
        <span className="badge">
          <IconQr size={12} /> код из QR
        </span>
      </div>

      <div className={`checkin-result checkin-${state}`} aria-live="polite">
        <div className="checkin-verdict">
          {state === "yes" ? "ЕСТЬ" : state === "no" ? "НЕТ" : "—"}
        </div>
        <div className="checkin-person">
          {result?.user ? (
            <>
              <span className="strong">{result.user.full_name}</span>
              <span className="tiny mono faint">{result.user.public_id}</span>
            </>
          ) : (
            <span className="muted small">{result?.status || "Введите код с QR-билета"}</span>
          )}
        </div>
        {result ? (
          <div className={`checkin-note ${result.present ? "ok" : "danger"}`}>
            {result.present ? <IconCheck size={15} /> : <IconX size={15} />} {result.status}
          </div>
        ) : null}
      </div>

      <div className="row" style={{ gap: 8, marginTop: 12 }}>
        <input
          className="input mono"
          value={token}
          onChange={(e) => {
            const value = e.target.value;
            setToken(value.includes(".") ? value : value.toUpperCase());
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") void check(token);
          }}
          placeholder="EF-YCC9RD или YCC9RD"
          aria-label="Код из QR"
        />
        <button className="btn btn-primary" disabled={busy || !token.trim()} onClick={() => void check(token)}>
          <IconCheck size={16} /> {busy ? "…" : "Проверить"}
        </button>
      </div>

      <div className="hint" style={{ marginTop: 10 }}>
        QR можно открыть обычной камерой телефона — откроется эта же проверка.
      </div>
    </div>
  );
}
