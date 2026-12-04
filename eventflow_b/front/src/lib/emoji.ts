// Лёгкий набор эмодзи: анимированные картинки Microsoft Fluent лежат в
// /static/vendor/fluent/<code>.webp, поэтому каталог с бекенда не нужен.
//
// Поверх лёгкого набора грузим полную карту «символ → анимация» с бекенда
// (/api/v1/emoji/map): любой юникод-эмодзи, для которого есть файл в
// /static/vendor/fluent, сразу заменяется на анимацию.

import { LIGHT_EMOJI, LIGHT_EMOJI_CODES } from "../api/types";

const FLUENT_BASE = "/static/vendor/fluent";

const CODE_BY_CHAR = new Map<string, string>();
for (const [char, code] of Object.entries(LIGHT_EMOJI_CODES)) {
  CODE_BY_CHAR.set(char, code);
  CODE_BY_CHAR.set(char.replace(/\uFE0F/g, ""), code);
}

// Динамическая карта: char (с сerializированным символом) → animated URL.
// Заполняется один раз из /api/v1/emoji/map.
let DYNAMIC_MAP: Record<string, string> | null = null;
let mapPromise: Promise<void> | null = null;

function loadDynamicMap(): Promise<void> {
  if (mapPromise) return mapPromise;
  mapPromise = fetch("/api/v1/emoji/map")
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error("map unavailable"))))
    .then((data) => {
      DYNAMIC_MAP = data?.map ?? {};
    })
    .catch(() => {
      DYNAMIC_MAP = {};
    });
  return mapPromise;
}

/** Порог: ждать загрузку карты не нужно — она доезжает параллельно. */
export function warmEmojiMap(): Promise<void> {
  return loadDynamicMap();
}

/** Код эмодзи (fire, +1…) или null, если символа нет ни в лёгком наборе,
 *  ни среди анимированных Fluent-файлов. */
export function emojiCode(char: string): string | null {
  const plain = char.replace(/\uFE0F/g, "");
  const fromLight = CODE_BY_CHAR.get(char) ?? CODE_BY_CHAR.get(plain);
  if (fromLight) return fromLight;
  if (DYNAMIC_MAP && DYNAMIC_MAP[char]) {
    const url = DYNAMIC_MAP[char];
    const m = url.match(/\/([^/]+)\.webp$/);
    return m ? m[1] : null;
  }
  return null;
}

/** Анимированный WebP Fluent для символа (основной источник картинки). */
export function animatedEmojiUrl(char: string): string | null {
  // Сначала явная динамическая ссылка из карты (точна, не надо реконструировать).
  if (DYNAMIC_MAP && DYNAMIC_MAP[char]) return DYNAMIC_MAP[char];
  const code = emojiCode(char);
  return code ? `${FLUENT_BASE}/${code}.webp` : null;
}

/** Сгенерированная SVG с бекенда — запасной источник, если WebP не загрузился. */
export function fallbackEmojiUrl(char: string): string | null {
  const code = emojiCode(char);
  return code ? `/api/v1/emoji/${code}.svg` : null;
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function allKnownChars(): string[] {
  const chars = new Set<string>(LIGHT_EMOJI);
  if (DYNAMIC_MAP) {
    for (const char of Object.keys(DYNAMIC_MAP)) {
      if (/^\p{Extended_Pictographic}/u.test(char)) chars.add(char);
    }
  }
  return [...chars].sort((a, b) => b.length - a.length);
}

/** Разбить текст на куски: обычный текст и отдельные символы эмодзи.
 *  Набор символов — лёгкий + все анимированные из карты бекенда. */
export function splitByEmoji(text: string): string[] {
  const chars = allKnownChars();
  if (!chars.length) return [text];
  const SPLIT_RE = new RegExp(`(${chars.map(escapeRegExp).join("|")})`, "gu");
  return text.split(SPLIT_RE).filter((part) => part !== "");
}
