// Фоновая анимация: «aafire»-огонь (классический demoscene-алгоритм),
// костёр, редкие искры, пузыри, звёздное небо или пиксельная сетка.
// Полностью на canvas, без зависимостей.
import { useEffect, useRef, useState } from "react";
import type { Backdrop } from "../state/backdrop";
import { getBackdrop, subscribeBackdrop } from "../state/backdrop";

const FIRE_W = 240;
const FIRE_H = 120;
const PIXEL_W = 160;
const PIXEL_H = 90;
const BUBBLE_W = 320;
const BUBBLE_H = 180;
const STAR_W = 480;
const STAR_H = 270;

type PixelParticle = { x: number; y: number; speed: number; hue: number; life: number };
type Bubble = { x: number; y: number; r: number; speed: number; drift: number; alpha: number };
type Star = {
  x: number;
  y: number;
  phase: number;
  speed: number;
  size: number;
  vx: number;
  vy: number;
  cool: boolean;
};
type StarPulse = { x: number; y: number; age: number; life: number; maxR: number };

function fireStep(buffer: Float32Array, width: number, height: number, seed: number, decay: number) {
  const bottom = (height - 1) * width;
  for (let x = 0; x < width; x += 1) {
    buffer[bottom + x] = Math.random() < seed ? 150 + Math.random() * 105 : 0;
  }
  for (let y = height - 2; y >= 0; y -= 1) {
    const row = y * width;
    const below = (y + 1) * width;
    for (let x = 0; x < width; x += 1) {
      const left = below + ((x - 1 + width) % width);
      const right = below + ((x + 1) % width);
      const value = (buffer[below + x] * 2 + buffer[left] + buffer[right]) / 4;
      buffer[row + x] = Math.max(0, value - decay - Math.random() * 2.4);
    }
  }
}

/** Палитра: фиолетовый низ → малиновый → оранжевый → жёлтый верх. */
function fireColor(value: number): [number, number, number, number] {
  const t = Math.max(0, Math.min(1, value / 235));
  const alpha = Math.min(255, Math.round(value * 1.65));
  if (t < 0.35) {
    const k = t / 0.35;
    return [Math.round(32 + k * 108), Math.round(8 + k * 18), Math.round(64 + k * 140), alpha];
  }
  if (t < 0.72) {
    const k = (t - 0.35) / 0.37;
    return [Math.round(140 + k * 95), Math.round(26 + k * 54), Math.round(204 - k * 150), alpha];
  }
  const k = (t - 0.72) / 0.28;
  return [Math.round(235 + k * 20), Math.round(80 + k * 150), Math.round(54 + k * 90), alpha];
}

/** Тёплая палитра костра: тёмно-красный → оранжевый → жёлтый. */
function warmColor(value: number): [number, number, number, number] {
  const t = Math.max(0, Math.min(1, value / 235));
  const alpha = Math.min(255, Math.round(value * 1.8));
  if (t < 0.45) {
    const k = t / 0.45;
    return [Math.round(120 + k * 110), Math.round(24 + k * 48), Math.round(6 + k * 14), alpha];
  }
  const k = (t - 0.45) / 0.55;
  return [Math.round(230 + k * 25), Math.round(72 + k * 160), Math.round(20 + k * 50), alpha];
}

export function AmbientBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [mode, setMode] = useState<Backdrop>(() => getBackdrop());
  const [reduced, setReduced] = useState(false);

  useEffect(() => subscribeBackdrop(setMode), []);

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (media) setReduced(media.matches);
    const onChange = () => setReduced(Boolean(media?.matches));
    media?.addEventListener?.("change", onChange);
    return () => media?.removeEventListener?.("change", onChange);
  }, []);

  useEffect(() => {
    if (mode === "off") return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const isFire = mode === "aafire" || mode === "embers" || mode === "campfire";
    const isPixel = mode === "pixel";
    const isBubbles = mode === "bubbles";
    const isStars = mode === "stars";

    canvas.width = isBubbles ? BUBBLE_W : isStars ? STAR_W : isPixel ? PIXEL_W : FIRE_W;
    canvas.height = isBubbles ? BUBBLE_H : isStars ? STAR_H : isPixel ? PIXEL_H : FIRE_H;
    ctx.imageSmoothingEnabled = !isPixel;

    const fire = new Float32Array(FIRE_W * FIRE_H);
    const particles: PixelParticle[] = Array.from({ length: 90 }, () => ({
      x: Math.random() * PIXEL_W,
      y: Math.random() * PIXEL_H,
      speed: 0.08 + Math.random() * 0.32,
      hue: [262, 286, 320, 190][Math.floor(Math.random() * 4)],
      life: 0.15 + Math.random() * 0.7,
    }));

    const bubbles: Bubble[] = Array.from({ length: 26 }, () => ({
      x: Math.random() * BUBBLE_W,
      y: Math.random() * BUBBLE_H,
      r: 3 + Math.random() * 14,
      speed: 0.12 + Math.random() * 0.5,
      drift: (Math.random() - 0.5) * 0.15,
      alpha: 0.12 + Math.random() * 0.35,
    }));

    const stars: Star[] = Array.from({ length: 120 }, () => ({
      x: Math.floor(Math.random() * STAR_W),
      y: Math.floor(Math.random() * STAR_H),
      phase: Math.random() * Math.PI * 2,
      speed: 0.012 + Math.random() * 0.05,
      size: Math.random() < 0.8 ? 1 : 2,
      vx: (Math.random() - 0.5) * 0.07,
      vy: (Math.random() - 0.5) * 0.045,
      cool: Math.random() < 0.35,
    }));

    const pulses: StarPulse[] = Array.from({ length: 3 }, () => ({
      x: Math.random() * STAR_W,
      y: Math.random() * STAR_H,
      age: Math.random() * 260,
      life: 260 + Math.random() * 180,
      maxR: 22 + Math.random() * 44,
    }));

    const image = ctx.createImageData(canvas.width, canvas.height);

    // Статичные градиенты создаём один раз, а не каждый кадр.
    const starBlue = ctx.createRadialGradient(
      canvas.width * 0.24,
      canvas.height * 0.3,
      0,
      canvas.width * 0.24,
      canvas.height * 0.3,
      canvas.width * 0.55,
    );
    starBlue.addColorStop(0, "rgba(59, 130, 246, 0.08)");
    starBlue.addColorStop(1, "rgba(59, 130, 246, 0)");

    const starIndigo = ctx.createRadialGradient(
      canvas.width * 0.78,
      canvas.height * 0.66,
      0,
      canvas.width * 0.78,
      canvas.height * 0.66,
      canvas.width * 0.5,
    );
    starIndigo.addColorStop(0, "rgba(99, 102, 241, 0.05)");
    starIndigo.addColorStop(1, "rgba(99, 102, 241, 0)");

    let frame = 0;
    let stopped = false;
    let last = 0;

    const drawFire = () => {
      const seed = mode === "embers" ? 0.22 : 0.92;
      const decay = mode === "embers" ? 4.2 : mode === "campfire" ? 1.7 : 2.1;
      fireStep(fire, FIRE_W, FIRE_H, seed, decay);
      const width = canvas.width;
      for (let i = 0; i < fire.length; i += 1) {
        const [r, g, b, a] = mode === "campfire" ? warmColor(fire[i]) : fireColor(fire[i]);
        const offset = i * 4;
        image.data[offset] = r;
        image.data[offset + 1] = g;
        image.data[offset + 2] = b;
        image.data[offset + 3] = a;
      }
      ctx.putImageData(image, 0, 0);
      // В режиме искр верх холста прозрачный — огонь живёт только внизу.
      if (mode === "embers") {
        ctx.clearRect(0, 0, width, Math.round(canvas.height * 0.28));
      }
    };

    const drawPixels = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const p of particles) {
        p.y -= p.speed;
        p.life -= 0.0025;
        if (p.y < 0 || p.life <= 0) {
          p.x = Math.random() * PIXEL_W;
          p.y = PIXEL_H + Math.random() * 8;
          p.life = 0.25 + Math.random() * 0.75;
        }
        const alpha = Math.max(0, Math.min(0.8, p.life));
        ctx.fillStyle = `hsla(${p.hue}, 78%, 62%, ${alpha})`;
        ctx.fillRect(Math.round(p.x), Math.round(p.y), frame % 8 === 0 ? 2 : 1, 2);
      }
      // Редкая сетка «пиксельного» фона.
      ctx.fillStyle = "rgba(139, 92, 246, 0.12)";
      for (let x = 0; x < PIXEL_W; x += 8) {
        for (let y = 0; y < PIXEL_H; y += 8) {
          if ((x + y + Math.floor(frame / 30)) % 24 === 0) ctx.fillRect(x, y, 1, 1);
        }
      }
    };

    const drawBubbles = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const bubble of bubbles) {
        bubble.y -= bubble.speed;
        bubble.x += bubble.drift;
        if (bubble.y + bubble.r < 0) {
          bubble.y = BUBBLE_H + bubble.r;
          bubble.x = Math.random() * BUBBLE_W;
        }
        if (bubble.x < -bubble.r) bubble.x = BUBBLE_W + bubble.r;
        if (bubble.x > BUBBLE_W + bubble.r) bubble.x = -bubble.r;
        const gradient = ctx.createRadialGradient(
          bubble.x - bubble.r * 0.3,
          bubble.y - bubble.r * 0.3,
          bubble.r * 0.1,
          bubble.x,
          bubble.y,
          bubble.r,
        );
        gradient.addColorStop(0, `rgba(190, 240, 255, ${bubble.alpha})`);
        gradient.addColorStop(0.7, `rgba(56, 189, 248, ${bubble.alpha * 0.35})`);
        gradient.addColorStop(1, "rgba(14, 165, 233, 0)");
        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.arc(bubble.x, bubble.y, bubble.r, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const drawStars = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const time = frame / 60;

      // Мягкие холодные пятна; градиенты созданы один раз.
      ctx.fillStyle = starBlue;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = starIndigo;
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Мягкие вспышки: медленно расходятся и гаснут без яркого ядра.
      for (const pulse of pulses) {
        pulse.age += 1;
        if (pulse.age > pulse.life) {
          pulse.x = Math.random() * canvas.width;
          pulse.y = Math.random() * canvas.height;
          pulse.age = 0;
          pulse.life = 260 + Math.random() * 180;
          pulse.maxR = 22 + Math.random() * 44;
        }
        const t = pulse.age / pulse.life;
        const radius = pulse.maxR * (0.15 + t * 0.85);
        const alpha = 0.1 * Math.sin(Math.PI * t);
        if (alpha <= 0.002) continue;
        const glow = ctx.createRadialGradient(pulse.x, pulse.y, 0, pulse.x, pulse.y, radius);
        glow.addColorStop(0, `rgba(191, 219, 254, ${alpha.toFixed(3)})`);
        glow.addColorStop(0.45, `rgba(96, 165, 250, ${(alpha * 0.55).toFixed(3)})`);
        glow.addColorStop(1, "rgba(59, 130, 246, 0)");
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(pulse.x, pulse.y, radius, 0, Math.PI * 2);
        ctx.fill();
      }

      // Звёзды медленно дрейфуют и мягко мерцают.
      for (const star of stars) {
        star.x += star.vx;
        star.y += star.vy;
        if (star.x < -2) star.x = canvas.width + 2;
        if (star.x > canvas.width + 2) star.x = -2;
        if (star.y < -2) star.y = canvas.height + 2;
        if (star.y > canvas.height + 2) star.y = -2;

        const twinkle = 0.5 + 0.5 * Math.sin(star.phase + time * star.speed * 2);
        const alpha = 0.1 + 0.38 * twinkle;
        const color = star.cool ? "191, 219, 254" : "226, 232, 240";
        ctx.fillStyle = `rgba(${color}, ${alpha.toFixed(3)})`;
        ctx.fillRect(Math.round(star.x), Math.round(star.y), star.size, star.size);
      }
    };

    const tick = (time: number) => {
      if (stopped) return;
      if (document.hidden) {
        if (!reduced) requestAnimationFrame(tick);
        return;
      }
      if (!last || time - last > 50) {
        last = time;
        frame += 1;
        if (isPixel) drawPixels();
        else if (isBubbles) drawBubbles();
        else if (isStars) drawStars();
        else drawFire();
      }
      if (!reduced) requestAnimationFrame(tick);
    };

    if (isPixel) drawPixels();
    else if (isBubbles) drawBubbles();
    else if (isStars) drawStars();
    else if (isFire) drawFire();
    if (!reduced) requestAnimationFrame(tick);

    return () => {
      stopped = true;
    };
  }, [mode, reduced]);

  if (mode === "off") return null;

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={`ambient-bg${mode === "pixel" ? " ambient-bg-full" : ""}${
        mode === "embers" ? " ambient-bg-embers" : ""
      }${mode === "bubbles" ? " ambient-bg-bubbles" : ""}${
        mode === "stars" ? " ambient-bg-stars" : ""
      }`}
    />
  );
}
