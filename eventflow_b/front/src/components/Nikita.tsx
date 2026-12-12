// Никита — пиксельный енот-ассистент EventFlow.
import type { CSSProperties } from "react";

export type NikitaPose = "idle" | "wave" | "think" | "happy" | "sad";

const POSES: Record<NikitaPose, string> = {
  idle: "/nikita/idle.png",
  wave: "/nikita/wave.png",
  think: "/nikita/think.png",
  happy: "/nikita/happy.png",
  sad: "/nikita/sad.png",
};

const POSES_HI: Record<NikitaPose, string> = {
  idle: "/nikita/idle-hi.png",
  wave: "/nikita/wave-hi.png",
  think: "/nikita/think-hi.png",
  happy: "/nikita/happy-hi.png",
  sad: "/nikita/sad-hi.png",
};

export function nikitaSrc(pose: NikitaPose): string {
  return POSES[pose];
}

export function Nikita({
  pose = "idle",
  size = 96,
  className = "",
  alt = "",
  style,
  eager = false,
  hi = false,
}: {
  pose?: NikitaPose;
  size?: number;
  className?: string;
  alt?: string;
  style?: CSSProperties;
  eager?: boolean;
  hi?: boolean;
}) {
  return (
    <img
      src={hi ? POSES_HI[pose] : POSES[pose]}
      alt={alt}
      width={size}
      height={size}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      draggable={false}
      className={`nikita nikita-${pose}${className ? ` ${className}` : ""}`}
      style={{ "--nikita-size": `${size}px`, ...style } as CSSProperties}
    />
  );
}
