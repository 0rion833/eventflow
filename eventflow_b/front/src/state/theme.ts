// Темы оформления: набор CSS-переменных + подходящий фон.
// Выбор хранится в localStorage и меняется в профиле.

import { setBackdrop } from "./backdrop";
import type { Backdrop } from "./backdrop";

export type Theme =
  | "aurora"
  | "violet"
  | "ocean"
  | "cosmos"
  | "forest"
  | "mint"
  | "sunset"
  | "graphite"
  | "pixel"
  | "campfire";

export interface ThemePreset {
  id: Theme;
  name: string;
  hint: string;
  backdrop: Backdrop;
  swatch: string;
}

export const THEMES: ThemePreset[] = [
  {
    id: "aurora",
    name: "Aurora",
    hint: "Глубокий тёмный и мягкое сияние",
    backdrop: "stars",
    swatch: "linear-gradient(135deg, #0f766e, #4f46e5)",
  },
  {
    id: "violet",
    name: "Фиолетовая",
    hint: "Классический EventFlow",
    backdrop: "aafire",
    swatch: "linear-gradient(135deg, #8b5cf6, #d946ef)",
  },
  {
    id: "ocean",
    name: "Тёмно-голубая",
    hint: "Глубина и пузырьки",
    backdrop: "bubbles",
    swatch: "linear-gradient(135deg, #0ea5e9, #22d3ee)",
  },
  {
    id: "cosmos",
    name: "Космос",
    hint: "Тёмное небо и мягкие звёзды",
    backdrop: "stars",
    swatch: "linear-gradient(135deg, #1e3a8a, #0b1120)",
  },
  {
    id: "forest",
    name: "Лесная",
    hint: "Тёмная зелень и прохлада",
    backdrop: "stars",
    swatch: "linear-gradient(135deg, #16a34a, #34d399)",
  },
  {
    id: "mint",
    name: "Мята",
    hint: "Глубокий бирюзовый",
    backdrop: "bubbles",
    swatch: "linear-gradient(135deg, #0d9488, #5eead4)",
  },
  {
    id: "sunset",
    name: "Закат",
    hint: "Бордовый и тёплый янтарь",
    backdrop: "embers",
    swatch: "linear-gradient(135deg, #be123c, #f59e0b)",
  },
  {
    id: "graphite",
    name: "Графит",
    hint: "Нейтральный тёмно-серый",
    backdrop: "stars",
    swatch: "linear-gradient(135deg, #3f3f46, #a1a1aa)",
  },
  {
    id: "pixel",
    name: "Pixel Night",
    hint: "Графит, лаванда и пиксельные детали",
    backdrop: "pixel",
    swatch: "linear-gradient(135deg, #7563ad, #c0adef)",
  },
  {
    id: "campfire",
    name: "Костёр",
    hint: "Оранжевая тема и живой огонь",
    backdrop: "campfire",
    swatch: "linear-gradient(135deg, #f97316, #facc15)",
  },
];

const KEY = "ef_theme";
const EVENT = "ef-theme-change";

export function getTheme(): Theme {
  try {
    const raw = localStorage.getItem(KEY) as Theme | null;
    if (raw && THEMES.some((theme) => theme.id === raw)) return raw;
  } catch {
    /* приватный режим */
  }
  return "pixel";
}

export function luminance(hex: string): number {
  const raw = (hex || "").trim().replace(/^#/, "");
  let r = 0;
  let g = 0;
  let b = 0;
  if (raw.length === 3) {
    r = parseInt(raw[0] + raw[0], 16);
    g = parseInt(raw[1] + raw[1], 16);
    b = parseInt(raw[2] + raw[2], 16);
  } else if (raw.length === 6) {
    r = parseInt(raw.slice(0, 2), 16);
    g = parseInt(raw.slice(2, 4), 16);
    b = parseInt(raw.slice(4, 6), 16);
  }
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return 0;
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
}

export function applyTheme(theme: Theme) {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = theme;
  applyTextMode();
}

/** Бинарный режим текста: тёмный фон → белый текст, светлый → чёрный.
 *  Яркость фона округляется к 0 или 1 (порог 0.5) — никаких серых промежуточных. */
export function applyTextMode() {
  const root = document.documentElement;
  const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
  const luma = bg && bg.startsWith("#") ? luminance(bg) : 0;
  root.dataset.mode = luma >= 0.5 ? "light" : "dark";
}

export function setTheme(theme: Theme) {
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* хранилище недоступно — тема всё равно применится */
  }
  applyTheme(theme);
  const preset = THEMES.find((item) => item.id === theme);
  if (preset) setBackdrop(preset.backdrop);
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(EVENT, { detail: theme }));
  }
}

export function subscribeTheme(listener: (theme: Theme) => void): () => void {
  const handler = (event: Event) => {
    const detail = (event as CustomEvent<Theme>).detail;
    listener(detail && THEMES.some((theme) => theme.id === detail) ? detail : getTheme());
  };
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
