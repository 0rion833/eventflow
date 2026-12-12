// Чат с помощником «Никита»: реальный API /api/v1/chat.
// Сервер сам решает, кто спрашивает (гость/участник/организатор) и какой
// контекст дать модели. Если модель не настроена, ответ приходит из
// офлайн-режима по данным БД — интерфейс показывает это честно.
import type { FormEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Nikita } from "./Nikita";
import type { NikitaPose } from "./Nikita";
import { ASSISTANT_EVENT } from "./magic";
import { api } from "../api/client";
import type { ChatAction, ChatMessage, ChatStatus } from "../api/types";
import { useAuth } from "../state/AuthContext";

type Bubble = { id: number; role: "assistant" | "user"; text: string; source?: string };

const GREETING =
  "Привет! Я Никита, помощник EventFlow. Подскажу, что есть в программе, куда вы записаны и как подготовить мероприятие.";

const GUEST_SUGGESTIONS = ["Какие мероприятия есть?", "Как записаться?", "Где мой QR-билет?"];

/** Действие модели → маршрут SPA. */
function actionTarget(action: ChatAction): string | null {
  switch (action.kind) {
    case "open_event":
      return action.event_id ? `/event/${action.event_id}` : null;
    case "open_program":
      return "/program";
    case "open_schedule":
      return "/schedule";
    case "create_event":
    case "open_admin":
      return "/admin";
    default:
      return null;
  }
}

export function EventFlowAssistant() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [typing, setTyping] = useState(false);
  const [pose, setPose] = useState<NikitaPose>("wave");
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [actions, setActions] = useState<ChatAction[]>([]);
  const [error, setError] = useState("");
  const [messages, setMessages] = useState<Bubble[]>([
    { id: 1, role: "assistant", text: GREETING },
  ]);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const nextId = useRef(2);
  const aliveRef = useRef(true);

  // Контекст мероприятия из адреса: /event/12 → 12.
  const eventId = (() => {
    const match = /^\/event\/(\d+)/.exec(location.pathname);
    return match ? Number(match[1]) : null;
  })();

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener(ASSISTANT_EVENT, onOpen);
    return () => window.removeEventListener(ASSISTANT_EVENT, onOpen);
  }, []);

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return;
    setPose("wave");
    const timer = window.setTimeout(() => {
      setPose((current) => (current === "wave" ? "idle" : current));
      inputRef.current?.focus();
    }, 1100);
    return () => window.clearTimeout(timer);
  }, [open]);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages, typing, open]);

  // Статус помощника и история диалога при открытии панели.
  useEffect(() => {
    if (!open || !user) return;
    let cancelled = false;
    api
      .chatStatus()
      .then((data) => {
        if (!cancelled) setStatus(data);
      })
      .catch(() => {
        /* статус не критичен: панель работает и без него */
      });
    api
      .chatHistory(eventId)
      .then((data) => {
        if (cancelled || data.messages.length === 0) return;
        setMessages([
          { id: 1, role: "assistant", text: GREETING },
          ...data.messages.map((m: ChatMessage) => ({
            id: m.id + 1,
            role: m.role,
            text: m.content,
            source: m.source,
          })),
        ]);
        nextId.current = data.messages.length + 2;
      })
      .catch(() => {
        /* истории нет — начинаем с приветствия */
      });
    return () => {
      cancelled = true;
    };
  }, [open, user, eventId]);

  const send = useCallback(
    async (raw: string) => {
      const question = raw.trim();
      if (!question || typing) return;

      if (!user) {
        setMessages((current) => [
          ...current,
          { id: nextId.current++, role: "user", text: question },
          {
            id: nextId.current++,
            role: "assistant",
            text: "Чтобы я мог помочь с записями и вашими мероприятиями, войдите в аккаунт. Гостям доступна программа в разделе «Программа».",
          },
        ]);
        setDraft("");
        return;
      }

      setMessages((current) => [
        ...current,
        { id: nextId.current++, role: "user", text: question },
      ]);
      setDraft("");
      setError("");
      setTyping(true);
      setPose("think");

      try {
        const reply = await api.chatAsk(question, eventId);
        if (!aliveRef.current) return;
        setMessages((current) => [
          ...current,
          {
            id: nextId.current++,
            role: "assistant",
            text: reply.answer,
            source: reply.source,
          },
        ]);
        setActions(reply.actions ?? []);
        setPose("happy");
        const idle = window.setTimeout(() => setPose("idle"), 1500);
        return () => window.clearTimeout(idle);
      } catch (err) {
        if (!aliveRef.current) return;
        setPose("idle");
        setError(err instanceof Error ? err.message : "Не удалось получить ответ");
      } finally {
        if (aliveRef.current) setTyping(false);
      }
    },
    [eventId, typing, user],
  );

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void send(draft);
  };

  const suggestions = status?.suggestions?.length ? status.suggestions : GUEST_SUGGESTIONS;
  const modeLabel =
    status === null
      ? "Помощник EventFlow"
      : status.mode === "model"
        ? `ИИ · ${status.model ?? "модель"}`
        : "Офлайн-режим по данным сайта";

  return (
    <div className="ef-assistant">
      {open ? (
        <section className="ef-assistant-panel" role="dialog" aria-modal="false" aria-label="Чат с Никитой">
          <header className="ef-assistant-head">
            <Nikita pose={pose} size={42} />
            <div className="ef-assistant-title">
              Никита
              <div className="ef-assistant-status">{modeLabel}</div>
            </div>
            <button
              type="button"
              className="ef-assistant-close"
              onClick={() => setOpen(false)}
              aria-label="Закрыть чат"
            >
              ×
            </button>
          </header>

          <div ref={scrollRef} className="ef-assistant-messages" aria-live="polite" aria-relevant="additions">
            {messages.map((message) => (
              <div key={message.id} className={`ef-assistant-message ${message.role}`}>
                {message.text}
              </div>
            ))}
            {typing ? (
              <div className="ef-assistant-message assistant">
                <span className="typing-dots" aria-label="Никита печатает">
                  <i /><i /><i />
                </span>
              </div>
            ) : null}
            {actions.length > 0 && !typing ? (
              <div className="ef-assistant-suggestions" aria-label="Действия">
                {actions.map((action) => {
                  const target = actionTarget(action);
                  if (!target) return null;
                  return (
                    <button
                      key={`${action.kind}-${action.event_id ?? 0}-${action.label}`}
                      type="button"
                      onClick={() => {
                        setActions([]);
                        setOpen(false);
                        navigate(target);
                      }}
                    >
                      {action.label || "Открыть"}
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>

          {error ? (
            <div className="error-box" role="alert" style={{ margin: "0 14px 8px" }}>
              {error}
            </div>
          ) : null}

          {messages.length <= 1 ? (
            <div className="ef-assistant-suggestions" aria-label="Примеры вопросов">
              {suggestions.map((suggestion) => (
                <button key={suggestion} type="button" onClick={() => void send(suggestion)}>
                  {suggestion}
                </button>
              ))}
            </div>
          ) : null}

          <form className="ef-assistant-form" onSubmit={submit}>
            <input
              ref={inputRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Напишите вопрос…"
              aria-label="Сообщение для Никиты"
              maxLength={500}
            />
            <button type="submit" disabled={!draft.trim() || typing}>
              Отправить
            </button>
          </form>
          <div className="ef-assistant-disclaimer">
            {status?.mode === "model"
              ? "Отвечает локальная модель. Проверяйте важные детали в карточке мероприятия."
              : "Модель не подключена: ответы собираются из данных сайта."}
          </div>
        </section>
      ) : null}

      <button
        type="button"
        className="ef-assistant-trigger"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? "Свернуть чат с Никитой" : "Открыть чат с Никитой"}
        aria-expanded={open}
        aria-haspopup="dialog"
      >
        <Nikita pose={open ? "happy" : "wave"} size={48} />
      </button>
    </div>
  );
}
