// Каталог эмодзи с бекенда (/api/v1/emoji) + пикер.
// Каталог грузится один раз на сессию и кэшируется в модуле.
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { EmojiEntry } from "../api/types";

/**
 * Картинка эмодзи с запасными источниками.
 *
 * Приоритет: анимированный PNG Microsoft Fluent → сгенерированный SVG →
 * системный символ. Если картинка не загрузилась, берём следующий источник,
 * а в крайнем случае показываем сам символ — пустых клеток не бывает.
 */
export function EmojiGlyph({
  char,
  sources,
  size = 28,
}: {
  char: string;
  sources: Array<string | null | undefined>;
  size?: number;
}) {
  const list = sources.filter((value): value is string => Boolean(value));
  const [index, setIndex] = useState(0);
  const src = list[index];

  if (!src) {
    return <span style={{ fontSize: Math.round(size * 0.8), lineHeight: 1 }}>{char}</span>;
  }

  return (
    <img
      className="emoji-glyph"
      src={src}
      alt={char}
      width={size}
      height={size}
      style={{ width: size, height: size }}
      loading="lazy"
      decoding="async"
      draggable={false}
      onError={() => setIndex((current) => current + 1)}
    />
  );
}

let catalogPromise: Promise<EmojiEntry[]> | null = null;

export function loadEmojiCatalog(): Promise<EmojiEntry[]> {
  if (!catalogPromise) {
    catalogPromise = api
      .emoji()
      .then((c) => c.emoji)
      .catch(() => {
        catalogPromise = null;
        return [] as EmojiEntry[];
      });
  }
  return catalogPromise;
}

export function useEmojiCatalog() {
  const [emoji, setEmoji] = useState<EmojiEntry[]>([]);
  useEffect(() => {
    let alive = true;
    loadEmojiCatalog().then((list) => {
      if (alive) setEmoji(list);
    });
    return () => {
      alive = false;
    };
  }, []);
  return emoji;
}

/** Лёгкий набор: по умолчанию пикер показывает только эти символы.
 *  Остальной каталог доступен через поиск. */
const QUICK_CODES = [
  "fire",
  "heart",
  "thumbsup",
  "tada",
  "joy",
  "clap",
  "rocket",
  "white_check_mark",
];

export function EmojiPicker({
  onPick,
  usedChars = [],
}: {
  onPick: (char: string) => void;
  usedChars?: string[];
}) {
  const catalog = useEmojiCatalog();
  const [query, setQuery] = useState("");

  const quick = useMemo(() => {
    if (!catalog.length) return [];
    const byCode = new Map(catalog.map((e) => [e.code.replace(/:/g, ""), e] as const));
    return QUICK_CODES.map((code) => byCode.get(code)).filter(Boolean) as EmojiEntry[];
  }, [catalog]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return catalog.slice(0, 240);
    return catalog
      .filter(
        (e) =>
          e.name.toLowerCase().includes(q) ||
          e.code.toLowerCase().includes(q) ||
          e.tags.some((t) => t.toLowerCase().includes(q)),
      )
      .slice(0, 240);
  }, [catalog, query]);

  if (!catalog.length) {
    return <div className="muted small" style={{ marginTop: 10 }}>Эмодзи загружаются…</div>;
  }

  const picks = query.trim() ? filtered : [...quick, ...filtered.filter((e) => !quick.includes(e))];

  return (
    <div>
      <input
        className="input emoji-search"
        placeholder="Поиск эмодзи: fire, tada, rocket…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        autoFocus
      />
      <div className="emoji-picker">
        {picks.map((e) => {
          const active = usedChars.includes(e.char);
          return (
            <button
              key={e.code}
              type="button"
              className="emoji-cell"
              title={`${e.code} — ${e.name}`}
              aria-label={`${e.name} ${e.github_style}`}
              style={active ? { background: "rgba(139,92,246,0.25)" } : undefined}
              onClick={() => onPick(e.char)}
            >
              <EmojiGlyph
                char={e.char}
                sources={[e.animated_url, e.static_url, e.svg_url]}
                size={28}
              />
            </button>
          );
        })}
        {picks.length === 0 && <div className="muted small">Ничего не найдено</div>}
      </div>
    </div>
  );
}
