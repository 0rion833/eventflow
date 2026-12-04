// Реакции на активность: ровно четыре лёгких эмодзи — огонь, сердце,
// лайк и праздник. Остальной каталог остаётся для комментариев.
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ReactionSummary } from "../api/types";
import { REACTION_EMOJI } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { animatedEmojiUrl, fallbackEmojiUrl } from "../lib/emoji";
import { EmojiGlyph } from "./EmojiPicker";

export function Reactions({ activityId }: { activityId: number }) {
  const { user } = useAuth();
  const toast = useToast();
  const [reactions, setReactions] = useState<ReactionSummary[]>([]);
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .reactions(activityId)
      .then((r) => alive && setReactions(r.reactions))
      .catch(() => alive && setLoadError("Не удалось загрузить реакции"));
    return () => {
      alive = false;
    };
  }, [activityId]);

  const byChar = new Map(reactions.map((r) => [r.emoji, r] as const));

  const toggle = async (char: string) => {
    if (!user) {
      toast.push("Войдите, чтобы ставить реакции", "info");
      return;
    }
    setBusy(true);
    try {
      const current = byChar.get(char);
      if (current?.mine) {
        await api.removeReaction(activityId, char);
        setReactions((list) =>
          list
            .map((r) => (r.emoji === char ? { ...r, count: r.count - 1, mine: false } : r))
            .filter((r) => r.count > 0),
        );
      } else {
        const res = await api.addReaction(activityId, char);
        setReactions(res.reactions);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Не удалось поставить реакцию");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="emoji-bar reaction-bar" aria-label="Реакции">
      {loadError ? (
        <span className="tiny faint" title={loadError}>
          реакции недоступны
        </span>
      ) : (
        REACTION_EMOJI.map((item) => {
          const current = byChar.get(item.char);
          const count = current?.count ?? 0;
          const mine = Boolean(current?.mine);
          return (
            <button
              key={item.char}
              type="button"
              className={`emoji-btn reaction-btn${mine ? " mine" : ""}`}
              onClick={() => void toggle(item.char)}
              disabled={busy}
              title={item.label}
              aria-pressed={mine}
            >
              <span className="reaction-glyph" aria-hidden="true">
                <EmojiGlyph
                  char={item.char}
                  sources={[animatedEmojiUrl(item.char), fallbackEmojiUrl(item.char)]}
                  size={18}
                />
              </span>
              {count > 0 ? <span className="tiny strong">{count}</span> : null}
            </button>
          );
        })
      )}
    </div>
  );
}
