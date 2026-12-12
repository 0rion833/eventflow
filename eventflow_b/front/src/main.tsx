import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { ToastProvider } from "./state/ToastContext";
import { applyTheme, getTheme } from "./state/theme";
import { warmEmojiMap } from "./lib/emoji";
import "./styles/tailwind.css";
import "./styles/tokens.css";
import "./styles/components.css";
import "./styles/layout.css";
import "./styles/magic.css";
import "./styles/landing.css";
import "./styles/responsive.css";

// Карта «эмодзи → анимация» подгружается заранее, чтобы комментарии сразу
// заменяли любой юникод-символ на анимированную картинку.
void warmEmojiMap();

// Короткая ссылка из QR: /s/<код> → /#/c/<код>.
const shortMatch = window.location.pathname.match(/^\/s\/(.+)$/);
if (shortMatch) {
  window.location.replace(`/#/c/${shortMatch[1]}${window.location.search}`);
}

// Тему применяем до первого рендера, чтобы не мигало дефолтными цветами.
applyTheme(getTheme());

// Роутер объявлен внутри App (HashRouter) — второй <Router> здесь не нужен.
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ToastProvider>
      <App />
    </ToastProvider>
  </React.StrictMode>,
);
