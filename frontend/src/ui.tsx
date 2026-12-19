import { createContext, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";

export type Q = { kind: string; value: any; unit: string; source: string };
export const fmt = (v: number | null | undefined, nd = 1) => v == null ? "–" : Number(v).toLocaleString("en-GB", { maximumFractionDigits: nd, minimumFractionDigits: 0 });
export const pct = (v: number | null | undefined) => v == null ? "–" : (v * 100).toLocaleString("en-GB", { maximumFractionDigits: 1 }) + "%";
export const dt = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

const KIND: Record<string, [string, string]> = {
  observed: ["Observed", "Counted directly from logged events."], calculated: ["Calculated", "Derived from logged events by the stated formula."],
  estimated: ["Estimated", "Output of a model under stated assumptions. Not an observation."], model_suggestion: ["Suggestion", "Proposed by a rule or a model. Needs review."],
  human_decision: ["Decision", "Recorded by a person."],
};
export function Tag({ kind, source }: { kind: string; source?: string }) {
  const [label, tip] = KIND[kind] ?? [kind, ""];
  return <span className={`tag tag-${kind}`} title={source ? `${tip} Source: ${source}` : tip}><span aria-hidden="true">{kind === "estimated" ? "≈" : kind === "observed" ? "●" : kind === "calculated" ? "ƒ" : kind === "human_decision" ? "✓" : "◇"}</span> {label}</span>;
}
export function Kpi({ label, q, render, note }: { label: string; q: Q; render?: (v: any) => string; note?: string }) {
  return <div className="kpi"><div className="kpi-label">{label}</div><div className="kpi-value">{render ? render(q.value) : fmt(q.value)}<small> {q.unit === "ratio" ? "" : q.unit}</small></div><Tag kind={q.kind} source={q.source} />{note && <div className="kpi-note">{note}</div>}</div>;
}
export function Card({ title, sub, actions, children, className = "", id }: { title?: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return <section className={`card ${className}`} id={id}>{(title || actions) && <header className="card-h"><div><h2>{title}</h2>{sub && <p className="sub">{sub}</p>}</div>{actions && <div className="row">{actions}</div>}</header>}{children}</section>;
}
export function State({ kind, title, children, onRetry }: { kind: "empty" | "loading" | "error" | "denied" | "offline" | "stale" | "partial"; title: string; children?: ReactNode; onRetry?: () => void }) {
  const icon = { empty: "○", loading: "…", error: "!", denied: "⊘", offline: "⌁", stale: "↻", partial: "◔" }[kind];
  return <div className={`state state-${kind}`} role={kind === "error" ? "alert" : "status"}><span className="state-ic" aria-hidden="true">{icon}</span><div><strong>{title}</strong>{children && <div className="sub">{children}</div>}{onRetry && <button className="btn sm" onClick={onRetry}>Retry</button>}</div></div>;
}
export function Seg<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  const id = useId();
  return <div className="field"><span id={id} className="field-l">{label}</span><div className="seg" role="radiogroup" aria-labelledby={id}>{options.map(([v, l]) => <button key={v} role="radio" aria-checked={v === value} className={v === value ? "on" : ""} onClick={() => onChange(v)}>{l}</button>)}</div></div>;
}
export function Dialog({ title, onClose, children, side }: { title: string; onClose: () => void; children: ReactNode; side?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => { window.removeEventListener("keydown", k); prev?.focus?.(); };
  }, [onClose]);
  return <div className={side ? "drawer" : "modal-wrap"} onMouseDown={(e) => { if (!side && e.target === e.currentTarget) onClose(); }}>
    <div className={side ? "drawer-in" : "modal"} role="dialog" aria-modal={!side} aria-label={title} tabIndex={-1} ref={ref}>
      <header className="card-h"><h2>{title}</h2><button className="btn ghost icon" aria-label={`Close ${title}`} onClick={onClose}>✕</button></header>{children}</div></div>;
}
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [s, set] = useState<{ data?: T; error?: any; loading: boolean }>({ loading: true });
  const [n, setN] = useState(0);
  useEffect(() => { let live = true; set((p) => ({ ...p, loading: true, error: undefined })); fn().then((data) => live && set({ data, loading: false }), (error) => live && set((p) => ({ data: p.data, error, loading: false }))); return () => { live = false; }; }, [...deps, n]); // eslint-disable-line
  return { ...s, reload: () => setN((x) => x + 1) };
}
export function Toasts({ items }: { items: { id: number; text: string; bad?: boolean }[] }) {
  return <div className="toasts" aria-live="polite">{items.map((t) => <div key={t.id} className={`toast ${t.bad ? "bad" : ""}`}>{t.text}</div>)}</div>;
}
export type Sel = { type: "run" | "variant" | "edge" | "case" | "node"; id?: string };
export type Store = {
  token: string; me: any; ws: any; wsId: string; setWsId: (id: string) => void; reloadMe: () => Promise<void>;
  runId: string | null; setRunId: (id: string | null) => void; run: any | null; reloadRun: () => void; runLoading: boolean; runError: any;
  sel: Sel; setSel: (s: Sel) => void; go: (page: string) => void; page: string; toast: (t: string, bad?: boolean) => void;
  presenter: boolean; canWrite: boolean; canReview: boolean; isAdmin: boolean; signOut: () => void;
};
export const Ctx = createContext<Store>(null as any);
export const useStore = () => useContext(Ctx);
export function DataTable({ caption, cols, rows }: { caption: string; cols: string[]; rows: (string | number)[][] }) {
  const [open, setOpen] = useState(false);
  return <div className="dtab"><button className="btn ghost sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"} data table</button>
    {open && <div className="scroll-x"><table className="tbl"><caption>{caption}</caption><thead><tr>{cols.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={typeof c === "number" ? "n" : ""}>{typeof c === "number" ? fmt(c, 2) : c}</td>)}</tr>)}</tbody></table></div>}</div>;
}
