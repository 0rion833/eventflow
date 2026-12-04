// Фон приложения: «aafire»-огонь, редкие искры или пиксельная сетка.
// Выбор хранится в localStorage и меняется кнопкой в навигации.

export type Backdrop =
  | "aafire"
  | "campfire"
  | "embers"
  | "bubbles"
  | "stars"
  | "pixel"
  | "off";

const KEY = "ef_backdrop";
const EVENT = "ef-backdrop-change";
const ORDER: Backdrop[] = [
  "aafire",
  "campfire",
  "embers",
  "bubbles",
  "stars",
  "pixel",
  "off",
];

export const BACKDROP_LABELS: Record<Backdrop, string> = {
  aafire: "Огонь aafire",
  campfire: "Костёр",
  embers: "Искры",
  bubbles: "Пузыри",
  stars: "Звёзды",
  pixel: "Пиксельный стиль",
  off: "Без анимации",
};

export function getBackdrop(): Backdrop {
  try {
    const raw = localStorage.getItem(KEY) as Backdrop | null;
    if (raw && ORDER.includes(raw)) return raw;
  } catch {
    /* приватный режим */
  }
  return "aafire";
}

export function setBackdrop(value: Backdrop) {
  try {
    localStorage.setItem(KEY, value);
  } catch {
    /* хранилище недоступно — фон всё равно переключится в памяти */
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: value }));
}

export function nextBackdrop(): Backdrop {
  const current = getBackdrop();
  return ORDER[(ORDER.indexOf(current) + 1) % ORDER.length];
}

export function subscribeBackdrop(listener: (value: Backdrop) => void): () => void {
  const handler = (event: Event) => {
    const detail = (event as CustomEvent<Backdrop>).detail;
    listener(detail && ORDER.includes(detail) ? detail : getBackdrop());
  };
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
