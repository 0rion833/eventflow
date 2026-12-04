// Тосты: короткие всплывающие сообщения об успехе/ошибке действия.
import React, { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";

type ToastKind = "ok" | "err" | "info";

interface Toast {
  id: number;
  kind: ToastKind;
  text: string;
}

interface ToastCtx {
  push: (text: string, kind?: ToastKind) => void;
  success: (text: string) => void;
  error: (text: string) => void;
}

const Ctx = createContext<ToastCtx | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const seq = useRef(0);

  const remove = useCallback((id: number) => {
    setToasts((list) => list.filter((t) => t.id !== id));
  }, []);

  const push = useCallback(
    (text: string, kind: ToastKind = "info") => {
      const id = ++seq.current;
      setToasts((list) => [...list, { id, kind, text }]);
      window.setTimeout(() => remove(id), kind === "err" ? 6000 : 4000);
    },
    [remove],
  );

  const value = useMemo<ToastCtx>(
    () => ({
      push,
      success: (text: string) => push(text, "ok"),
      error: (text: string) => push(text, "err"),
    }),
    [push],
  );

  return (
    <Ctx.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`} onClick={() => remove(t.id)}>
            <span className="toast-icon">
              {t.kind === "ok" ? "✅" : t.kind === "err" ? "⚠️" : "ℹ️"}
            </span>
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}

export function useToast(): ToastCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useToast вне ToastProvider");
  return ctx;
}
