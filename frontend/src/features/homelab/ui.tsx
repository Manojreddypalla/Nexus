import React, { useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, X } from "lucide-react";
import { Data, percent, when } from "./api";

export function Badge({ state }: { state?: string | boolean | null }) {
  const label = typeof state === "boolean" ? state ? "Online" : "Unavailable" : String(state || "Unknown").replace(/_/g, " ");
  const key = label.toLowerCase();
  const tone = ["online", "running", "active", "healthy", "up", "connected", "available"].includes(key) ? "good" : ["failed", "unhealthy", "authentication failed", "host key mismatch", "credentials unavailable", "offline"].includes(key) ? "bad" : ["paused", "degraded", "unreachable", "connection lost"].includes(key) ? "warn" : "neutral";
  return <span className={`hl-badge hl-${tone}`}><span className="hl-dot" />{label}</span>;
}
export function ErrorNote({ error }: { error: any }) {
  return <div role="alert" className="hl-error"><AlertCircle size={16} /><span>{error?.message || String(error || "Unable to load this information.")}</span></div>;
}
export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return <div className="hl-empty"><div className="font-medium text-zinc-200">{title}</div>{children && <div className="mt-2 text-sm text-zinc-500">{children}</div>}</div>;
}
export function Panel({ title, extra, children, className = "" }: { title?: string; extra?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return <section className={`hl-panel ${className}`}>{title && <div className="hl-panel-title"><h2>{title}</h2>{extra}</div>}{children}</section>;
}
export function Meter({ value }: { value: number | null }) {
  return <div className="hl-meter" aria-label={value == null ? "Measurement unavailable" : percent(value)}>{value != null && <div style={{ width: `${value}%` }} className={value > 90 ? "hl-meter-danger" : ""} />}</div>;
}
export function Stat({ label, value, detail, usage }: { label: string; value: React.ReactNode; detail?: React.ReactNode; usage?: number | null }) {
  return <div className="hl-stat"><div className="hl-eyebrow">{label}</div><div className="hl-stat-value">{value}</div>{usage !== undefined && <Meter value={usage} />}<div className="hl-stat-detail">{detail || "No additional measurement"}</div></div>;
}
export function Modal({ title, children, onClose, busy = false, wide = false }: { title: string; children: React.ReactNode; onClose: () => void; busy?: boolean; wide?: boolean }) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const oldFocus = document.activeElement as HTMLElement | null;
    const original = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    box.current?.focus();
    return () => { document.body.style.overflow = original; oldFocus?.focus(); };
  }, []);
  return createPortal(<div className="hl-modal-overlay" onMouseDown={e => { if (e.target === e.currentTarget && !busy) onClose(); }}>
    <div className={`hl-modal ${wide ? "hl-modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1} ref={box} onKeyDown={e => {
      if (e.key === "Escape" && !busy) { e.stopPropagation(); onClose(); }
      if (e.key === "Tab") {
        const nodes = box.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href]');
        if (!nodes?.length) { e.preventDefault(); return; }
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === box.current)) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    }}><div className="hl-modal-title"><h2 id={id}>{title}</h2><button type="button" className="hl-icon-button" aria-label="Close dialog" disabled={busy} onClick={onClose}><X size={18} /></button></div><div className="hl-modal-body">{children}</div></div>
  </div>, document.body);
}
export function Field({ label, children, help }: { label: string; children: React.ReactNode; help?: string }) {
  return <label className="hl-field"><span>{label}</span>{children}{help && <small>{help}</small>}</label>;
}
export function Timestamp({ data, category }: { data: Data; category: string }) {
  const stamp = data.timestamps?.[category];
  return <span className="text-xs text-zinc-500" title={when(stamp)}>Observed: {stamp ? when(stamp) : "Not yet collected"}</span>;
}
export function JsonDetails({ value }: { value: any }) {
  const [open, setOpen] = React.useState(false);
  return <details onToggle={e => setOpen(e.currentTarget.open)}><summary className="hl-link cursor-pointer">Inspect sample</summary>{open && <pre className="hl-code mt-2 max-w-xl">{JSON.stringify(value, null, 2)}</pre>}</details>;
}
export function Unavailable({ data }: { data: any }) {
  return data?.unavailable ? <div className="hl-notice">{data.reason || "This category is unavailable for the configured SSH account."}</div> : null;
}
