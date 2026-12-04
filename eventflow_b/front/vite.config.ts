import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Адрес бекенда для прокси берём из VITE_API_PROXY (его выставляет run.py),
// иначе — 8000: порт бекенда по умолчанию (run.py и .env).
const proxyTarget = process.env.VITE_API_PROXY ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  server: {
    // 8080 — порт сайта; run.py передаёт его же флагом --port.
    port: Number(process.env.FRONT_PORT ?? 8080),
    strictPort: true,
    watch: {
      // Редакторы и инструменты делают атомарную запись через временные папки
      // вида `.File.tsx.<pid>.<uuid>.tmpdir/`. Если watcher попробует следить
      // за таким файлом, он падает с EBUSY и vite завершается — исключаем их.
      ignored: ["**/.*.tmpdir/**", "**/*.tmpdir/**", "**/*.tmp"],
    },
    proxy: {
      "/api": proxyTarget,
      "/static": proxyTarget,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "es2020",
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts",
  },
});