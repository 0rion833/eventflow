// Постер мероприятия: картинка 1080×1350 для соцсетей и печати.
// Генерируется на лету из данных мероприятия (SVG → PNG в модалке),
// без серверных ключей и внешних сервисов. Цвета берутся из текущей темы.
import { useCallback, useRef, useState } from "react";
import type { EventItem } from "../api/types";
import { useToast } from "../state/ToastContext";
import { dateRange } from "../lib/format";
import { Modal } from "./ui";
import { IconDownload } from "./Icons";

const W = 1080;
const H = 1350;
const TITLE_CHARS = 15;

function themeColors() {
  const s = getComputedStyle(document.documentElement);
  const pick = (name: string, fallback: string) => {
    const v = s.getPropertyValue(name).trim();
    return v || fallback;
  };
  return {
    bg: pick("--bg", "#07050c"),
    bgSoft: pick("--bg-soft", "#0d0917"),
    violet: pick("--violet", "#8b5cf6"),
    violetDeep: pick("--violet-deep", "#6d28d9"),
    text: pick("--text", "#f5f2fb"),
    textDim: pick("--text-dim", "#a9a2bd"),
  };
}

function wrapTitle(title: string, max: number): string[] {
  const words = title.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let cur = "";
  for (const word of words) {
    const candidate = cur ? cur + " " + word : word;
    if (candidate.length > max) {
      if (cur) lines.push(cur);
      cur = word;
    } else {
      cur = candidate;
    }
  }
  if (cur) lines.push(cur);
  return lines.slice(0, 6);
}

export function PosterModal({
  event,
  onClose,
}: {
  event: EventItem;
  onClose: () => void;
}) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const colors = useCallback(themeColors, [])();

  const range = dateRange(event.starts_at, event.ends_at);
  const titleLines = wrapTitle(event.title || "Мероприятие", TITLE_CHARS);
  const organizerName =
    event.organizer?.full_name || event.organizer?.username || "";

  const metaBits = [
    event.scale_name || "Мероприятие",
    event.address ? event.address : undefined,
  ].filter(Boolean) as string[];

  const save = useCallback(() => {
    const svg = svgRef.current;
    if (!svg || busy) return;
    setBusy(true);
    try {
      const xml = new XMLSerializer().serializeToString(svg);
      const src =
        "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = W;
        canvas.height = H;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          setBusy(false);
          return;
        }
        ctx.drawImage(img, 0, 0, W, H);
        canvas.toBlob((blob) => {
          setBusy(false);
          if (!blob) {
            toast.push("Не удалось сохранить постер", "err");
            return;
          }
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `eventflow-poster-${event.id}.png`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 1500);
          toast.success("Постер сохранён (PNG)");
        }, "image/png");
      };
      img.onerror = () => {
        setBusy(false);
        toast.push("Не удалось отрисовать постер", "err");
      };
      img.src = src;
    } catch {
      setBusy(false);
      toast.push("Не удалось создать постер", "err");
    }
  }, [busy, event.id, toast]);

  const yTitle = 560 - (titleLines.length - 1) * 30;

  return (
    <Modal title="Постер мероприятия" subtitle="Скачайте и поделитесь в соцсетях" onClose={onClose} size="lg">
      <div className="poster-wrap">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          width="100%"
          height="auto"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label={`Постер мероприятия «${event.title || ""}»`}
        >
          <defs>
            <linearGradient id="poster-bg" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={colors.violetDeep} />
              <stop offset="45%" stopColor={colors.bgSoft} />
              <stop offset="100%" stopColor={colors.bg} />
            </linearGradient>
            <radialGradient id="poster-glow" cx="0.5" cy="0.12" r="0.8">
              <stop offset="0%" stopColor={colors.violet} stopOpacity="0.55" />
              <stop offset="100%" stopColor={colors.violet} stopOpacity="0" />
            </radialGradient>
          </defs>

          <rect width={W} height={H} fill="url(#poster-bg)" />
          <rect width={W} height={H} fill="url(#poster-glow)" />

          {/* Верхняя плашка */}
          <text x="80" y="120" fill={colors.text} fontSize="40" fontWeight="800" letterSpacing="6">
            EVENTFLOW
          </text>
          <text x="80" y="164" fill={colors.textDim} fontSize="26" letterSpacing="4">
            МЕРОПРИЯТИЕ
          </text>
          <rect x="80" y="190" width="140" height="8" rx="4" fill={colors.violet} />

          {/* Название */}
          {titleLines.map((line, i) => (
            <text
              key={i}
              x="80"
              y={yTitle + i * 92}
              fill={colors.text}
              fontSize="96"
              fontWeight="800"
              letterSpacing="1"
            >
              {line}
            </text>
          ))}

          {/* Дата и детали */}
          <text x="80" y={950} fill={colors.violet} fontSize="64" fontWeight="700">
            {range}
          </text>
          {metaBits.map((bit, i) => (
            <text key={i} x="80" y={1030 + i * 54} fill={colors.textDim} fontSize="34">
              {bit}
            </text>
          ))}

          {/* Низ */}
          <rect x="0" y="1210" width={W} height="2" fill={colors.textDim} opacity="0.25" />
          <text x="80" y="1270" fill={colors.textDim} fontSize="30">
            {organizerName ? `Организатор: ${organizerName}` : "Регистрация открыта"}
          </text>
          <text x="80" y="1314" fill={colors.textDim} fontSize="24">
            eventflow
          </text>
        </svg>
      </div>

      <div className="row" style={{ marginTop: 18, justifyContent: "flex-end", gap: 8 }}>
        <button className="btn btn-ghost" onClick={onClose}>
          Закрыть
        </button>
        <button className="btn btn-primary" onClick={() => void save()} disabled={busy}>
          <IconDownload size={16} /> {busy ? "Готовим…" : "Скачать PNG"}
        </button>
      </div>
    </Modal>
  );
}