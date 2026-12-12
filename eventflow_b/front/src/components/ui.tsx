// Мелкие переиспользуемые UI-блоки.
import React, { useEffect } from "react";
import { createPortal } from "react-dom";
import { IconX } from "./Icons";

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="row" style={{ gap: 10, color: "var(--text-dim)" }}>
      <span className="spinner" />
      {label ? <span className="small">{label}</span> : null}
    </div>
  );
}

export function LoadingCards({ count = 3 }: { count?: number }) {
  return (
    <div className="grid grid-auto">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton" style={{ minHeight: 150 }} />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  text,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  text?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <img className="empty-raccoon" src="/nikita/sad-hi.png" alt="" width={104} height={104} loading="lazy" />
      <div className="empty-title">{title}</div>
      {text ? <div className="muted small" style={{ maxWidth: 460, margin: "0 auto 14px" }}>{text}</div> : null}
      {action}
    </div>
  );
}

export function Stat({
  value,
  label,
  hint,
}: {
  value: React.ReactNode;
  label: string;
  hint?: string;
}) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {hint ? <div className="tiny faint" style={{ marginTop: 4 }}>{hint}</div> : null}
    </div>
  );
}

export function ProgressBar({ value, max }: { value: number; max: number }) {
  const percent = max > 0 ? Math.min(100, Math.round((value / max) * 100)) : 0;
  const full = percent >= 90;
  return (
    <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
      <div className={`progress-bar${full ? " warn" : ""}`} style={{ width: `${percent}%` }} />
    </div>
  );
}

export function Modal({
  title,
  subtitle,
  onClose,
  children,
  size,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
  size?: "lg";
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);

  return createPortal(
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className={`modal${size === "lg" ? " modal-lg" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <div>
            <h3>{title}</h3>
            {subtitle ? <div className="muted small" style={{ marginTop: 4 }}>{subtitle}</div> : null}
          </div>
          <button className="modal-close" onClick={onClose} aria-label="Закрыть">
            <IconX size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="form-field">
      <label className="label">{label}</label>
      {children}
      {hint ? <div className="hint">{hint}</div> : null}
    </div>
  );
}

export function PageHead({
  eyebrow,
  title,
  lead,
  actions,
}: {
  eyebrow?: string;
  title: string;
  lead?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="row between page-head" style={{ marginBottom: 24 }}>
      <div>
        {eyebrow ? <div className="eyebrow" style={{ marginBottom: 6 }}>{eyebrow}</div> : null}
        <h1 style={{ fontSize: "clamp(26px, 3vw, 36px)" }}>{title}</h1>
        {lead ? <div className="muted" style={{ marginTop: 6, maxWidth: 640 }}>{lead}</div> : null}
      </div>
      {actions ? <div className="row" style={{ gap: 8 }}>{actions}</div> : null}
    </div>
  );
}
