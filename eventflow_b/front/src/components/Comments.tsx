// Комментарии под мероприятием: живая замена слов на эмодзи, лёгкий набор
// символов, удаление своих сообщений и переход в профиль автора.
import type { FormEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Comment } from "../api/types";
import { LIGHT_EMOJI } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { emojify } from "../lib/emojify";
import { animatedEmojiUrl, fallbackEmojiUrl, splitByEmoji } from "../lib/emoji";
import { EmojiGlyph } from "./EmojiPicker";
import { IconTrash } from "./Icons";

function initials(name?: string | null) {
  const source = (name || "").trim();
  if (!source) return "EF";
  return source
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

function commentDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Текст комментария: эмодзи из лёгкого набора рисуются анимированной картинкой. */
function CommentText({ text }: { text: string }) {
  const parts = splitByEmoji(text);
  return (
    <div className="comment-text">
      {parts.map((part, index) => {
        const animated = animatedEmojiUrl(part);
        if (!animated) return <span key={index}>{part}</span>;
        return (
          <EmojiGlyph
            key={index}
            char={part}
            sources={[animated, fallbackEmojiUrl(part)]}
            size={18}
          />
        );
      })}
    </div>
  );
}

function Avatar({ src, name }: { src?: string | null; name?: string | null }) {
  if (src) {
    return <img className="avatar comment-avatar-img" src={src} alt="" loading="lazy" />;
  }
  return <span className="avatar comment-avatar">{initials(name)}</span>;
}

export function Comments({
  eventId,
  accessToken,
}: {
  eventId: number;
  accessToken?: string;
}) {
  const { user } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState<Comment[]>([]);
  const [total, setTotal] = useState(0);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);
  // Защита от setState после размонтирования: запрос завершился, а компонента
  // уже нет — обновлять состояние нельзя.
  const aliveRef = useRef(true);

  const load = useCallback(
    async (offset = 0) => {
      try {
        const data = await api.comments(eventId, { access_token: accessToken, limit: 50, offset });
        if (!aliveRef.current) return;
        setItems((current) => (offset === 0 ? data.comments : [...current, ...data.comments]));
        setTotal(data.total);
        setLoadError("");
      } catch {
        if (!aliveRef.current) return;
        if (offset === 0) {
          setItems([]);
          // Показываем, что комментарии не загрузились, а не «их нет».
          setLoadError("Не удалось загрузить комментарии");
        }
      } finally {
        if (aliveRef.current) setLoading(false);
      }
    },
    [eventId, accessToken],
  );

  useEffect(() => {
    aliveRef.current = true;
    setLoading(true);
    setItems([]);
    void load(0);
    return () => {
      aliveRef.current = false;
    };
  }, [load]);

  const changeText = (value: string) => {
    // Моментальная замена: пользователь видит эмодзи ещё до отправки.
    setText(emojify(value));
  };

  const insertEmoji = (char: string) => {
    const input = inputRef.current;
    if (!input) {
      setText((value) => value + char);
      return;
    }
    const start = input.selectionStart ?? text.length;
    const end = input.selectionEnd ?? text.length;
    const next = `${text.slice(0, start)}${char}${text.slice(end)}`;
    setText(next);
    requestAnimationFrame(() => {
      input.focus();
      input.setSelectionRange(start + char.length, start + char.length);
    });
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!user) {
      toast.push("Войдите, чтобы оставить комментарий", "info");
      return;
    }
    const value = text.trim();
    if (!value) return;
    setBusy(true);
    try {
      const created = await api.addComment(eventId, value, accessToken);
      setItems((list) => [...list, created]);
      setTotal((n) => n + 1);
      setText("");
      toast.success("Комментарий добавлен");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось отправить комментарий");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (comment: Comment) => {
    if (!window.confirm("Удалить комментарий?")) return;
    try {
      await api.deleteComment(eventId, comment.id, accessToken);
      setItems((list) => list.filter((item) => item.id !== comment.id));
      setTotal((n) => Math.max(0, n - 1));
      toast.success("Комментарий удалён");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось удалить комментарий");
    }
  };

  return (
    <section className="comments" id="comments">
      <div className="row between" style={{ alignItems: "baseline", marginBottom: 14 }}>
        <h2 style={{ fontSize: "clamp(20px, 2vw, 26px)" }}>Комментарии</h2>
        <span className="badge">{total}</span>
      </div>

      {user ? (
        <form className="comment-form" onSubmit={submit}>
          <div className="comment-form-head">
            <Avatar src={user.avatar_url} name={user.full_name || user.username} />
            <input
              ref={inputRef}
              className="input"
              value={text}
              onChange={(e) => changeText(e.target.value)}
              placeholder="Напишите пару слов… «огонь» само станет 🔥"
              maxLength={2000}
              aria-label="Текст комментария"
            />
          </div>
          <div className="comment-tools">
            <div className="light-emoji-row" aria-label="Быстрые эмодзи">
              {LIGHT_EMOJI.map((char) => (
                <button
                  key={char}
                  type="button"
                  className="light-emoji"
                  onClick={() => insertEmoji(char)}
                  aria-label={`Вставить ${char}`}
                >
                  <EmojiGlyph
                    char={char}
                    sources={[animatedEmojiUrl(char), fallbackEmojiUrl(char)]}
                    size={20}
                  />
                </button>
              ))}
            </div>
            <button className="btn btn-primary btn-sm" disabled={busy || !text.trim()}>
              {busy ? "Отправляем…" : "Отправить"}
            </button>
          </div>
        </form>
      ) : (
        <div className="comment-login">
          <span className="muted small">Войдите, чтобы участвовать в обсуждении.</span>
          <Link to="/login" className="btn btn-ghost btn-sm">
            Войти
          </Link>
        </div>
      )}

      {loading ? (
        <div className="muted small" style={{ marginTop: 18 }}>
          Загружаем комментарии…
        </div>
      ) : loadError ? (
        <div className="muted small" style={{ marginTop: 18 }}>
          {loadError}
        </div>
      ) : items.length === 0 ? (
        <div className="comment-empty">
          Пока тихо. Будьте первым, кто оставит комментарий.
        </div>
      ) : (
        <div className="comment-list">
          {items.map((comment) => {
            const name = comment.user.full_name || comment.user.username;
            return (
              <article className="comment" key={comment.id}>
                <Avatar src={comment.user.avatar_url} name={name} />
                <div className="comment-body">
                  <div className="comment-meta">
                    {comment.user.public_code ? (
                      <Link to={`/profile/${comment.user.public_code}`} className="comment-author">
                        {name}
                      </Link>
                    ) : (
                      <span className="comment-author">{name}</span>
                    )}
                    {comment.user.organizer_plus ? (
                      <span className="badge badge-accent tiny-badge">Организатор+</span>
                    ) : null}
                    <span className="tiny faint">{commentDate(comment.created_at)}</span>
                    {comment.can_delete ? (
                      <button
                        className="comment-delete"
                        onClick={() => void remove(comment)}
                        aria-label="Удалить комментарий"
                        title="Удалить"
                      >
                        <IconTrash size={13} />
                      </button>
                    ) : null}
                  </div>
                  <CommentText text={comment.text} />
                </div>
              </article>
            );
          })}
          {items.length < total ? (
            <button className="btn btn-ghost btn-sm" onClick={() => void load(items.length)}>
              Показать ещё ({total - items.length})
            </button>
          ) : null}
        </div>
      )}
    </section>
  );
}
