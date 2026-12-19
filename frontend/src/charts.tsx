import { useEffect, useRef, useState } from "react";
import { DataTable, fmt, type Sel } from "./ui";

/** Directly-follows graph. Edge width encodes transition count; loops are dashed and labelled, not colour-only. */
export function ProcessMap({ analysis, sel, onSel, delay, modeled, label }: { analysis: any; sel: Sel; onSel: (s: Sel) => void; delay: boolean; modeled?: Record<string, any>; label?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(900);
  useEffect(() => { const el = box.current; if (!el) return; const ro = new ResizeObserver(() => setW(el.clientWidth)); ro.observe(el); setW(el.clientWidth); return () => ro.disconnect(); }, []);
  const nodes: any[] = analysis.nodes;
  const edges: any[] = analysis.edges.map((e: any) => modeled?.[e.id] ? { ...e, mean_wait_h: modeled[e.id].mean_wait_h, changed: true } : e);
  const vertical = w < 620;
  const n = nodes.length, NW = vertical ? Math.min(220, w - 150) : Math.max(92, Math.min(150, (w - 40) / n - 46)), NH = 46;
  const step = vertical ? 96 : (w - NW - 24) / Math.max(1, n - 1);
  const W = vertical ? w : w, H = vertical ? step * (n - 1) + NH + 30 : 250;
  const idx = new Map(nodes.map((d, i) => [d.id, i]));
  const main = (i: number) => (vertical ? 15 + NH / 2 + i * step : 12 + NW / 2 + i * step);
  const cross = vertical ? Math.min(w / 2 - 20, NW / 2 + 16) : 108;
  const P = (m: number, c: number) => (vertical ? `${c},${m}` : `${m},${c}`);
  const maxC = Math.max(1, ...edges.map((e) => e.count.value)), maxWt = Math.max(1e-9, ...edges.map((e) => e.mean_wait_h.value));
  const half = vertical ? NH / 2 : NW / 2;
  return <div ref={box} className="pmap">
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="group" aria-label={label ?? "Process map: steps and transitions between them"}>
      <defs><marker id={`arr${modeled ? "m" : ""}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="13" markerHeight="13" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="context-stroke" /></marker></defs>
      {edges.map((e) => {
        const a = idx.get(e.source)!, b = idx.get(e.target)!; if (a === undefined || b === undefined) return null;
        const sw = 1.5 + 8.5 * (e.count.value / maxC), span = b - a, on = sel.type === "edge" && sel.id === e.id;
        let d: string, lm: number, lc: number;
        if (span === 1) { d = `M${P(main(a) + half, cross)} L${P(main(b) - half - 2, cross)}`; lm = (main(a) + main(b)) / 2 - (vertical ? 0 : 4); lc = cross - (vertical ? -34 : 14); }
        else {
          const dir = span < 0 ? 1 : -1, off = (vertical ? NW / 2 + 26 : NH / 2 + 30) + Math.abs(span) * (vertical ? 16 : 22);
          const c0 = cross + dir * (vertical ? NW / 2 : NH / 2);
          d = `M${P(main(a) + (span < 0 ? -10 : 10), c0)} Q${P((main(a) + main(b)) / 2, cross + dir * off * 1.35)} ${P(main(b) + (span < 0 ? 10 : -10), c0 + dir * 3)}`;
          lm = (main(a) + main(b)) / 2; lc = cross + dir * (off * 0.72 + (vertical ? 0 : 8));
        }
        const label = `${e.source} to ${e.target}: ${e.count.value} transitions, mean wait ${fmt(e.mean_wait_h.value)} hours${e.is_loop ? ", loop back to an earlier step" : ""}`;
        return <g key={e.id} className={`pedge ${e.is_loop ? "loop" : ""} ${on ? "on" : ""} ${e.changed ? "changed" : ""}`} tabIndex={0} role="button" aria-pressed={on} aria-label={label} onClick={() => onSel({ type: "edge", id: e.id })} onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onSel({ type: "edge", id: e.id }); } }}>
          <title>{label}</title>
          <path d={d} fill="none" stroke="transparent" strokeWidth={Math.max(24, sw + 14)} />
          <path className="pe" d={d} fill="none" strokeWidth={sw} strokeDasharray={e.is_loop ? "9 5" : undefined} markerEnd={`url(#arr${modeled ? "m" : ""})`} style={delay ? { strokeOpacity: 0.35 + 0.65 * (e.mean_wait_h.value / maxWt) } : undefined} />
          <text x={vertical ? lc : lm} y={vertical ? lm : lc} textAnchor={vertical ? "start" : "middle"} className="pl">{e.count.value}{e.is_loop ? " ↺ loop" : ""}{delay ? ` · ${e.changed ? "≈" : ""}${fmt(e.mean_wait_h.value)} h` : ""}</text>
        </g>;
      })}
      {nodes.map((d, i) => {
        const on = sel.type === "node" && sel.id === d.id, x = vertical ? cross - NW / 2 : main(i) - NW / 2, y = vertical ? main(i) - NH / 2 : cross - NH / 2;
        return <g key={d.id} className={`pnode ${on ? "on" : ""} ${analysis.rework.activity === d.id ? "focus" : ""}`} tabIndex={0} role="button" aria-pressed={on} aria-label={`${d.id}: ${d.count.value} events`} onClick={() => onSel({ type: "node", id: d.id })} onKeyDown={(k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onSel({ type: "node", id: d.id }); } }}>
          <rect x={x} y={y} width={NW} height={NH} rx="var(--radius-sm)" />
          <text x={x + NW / 2} y={y + 19} textAnchor="middle" className="pn">{d.id.length > 17 ? d.id.slice(0, 16) + "…" : d.id}</text>
          <text x={x + NW / 2} y={y + 35} textAnchor="middle" className="pc">{d.count.value} events</text>
        </g>;
      })}
    </svg>
    <div className="legend"><span><i className="lg-line" /> width = transitions (observed)</span><span><i className="lg-line loop" /> dashed ↺ = returns to an earlier step</span>{delay && <span>stronger line = longer mean wait (calculated)</span>}</div>
  </div>;
}

/** Two distributions as small multiples on one shared x axis and one shared y scale. */
export function MatchedHistogram({ hist, labelA, labelB, kindB }: { hist: any; labelA: string; labelB: string; kindB: string }) {
  const W = 560, H = 96, L = 36, B = 20;
  if (!hist?.edges?.length) return null;
  const max = Math.max(1, ...hist.a, ...hist.b), n = hist.a.length, bw = (W - L - 6) / n;
  const [tip, setTip] = useState<string | null>(null);
  const panel = (vals: number[], label: string, cls: string, axis: boolean) => <svg viewBox={`0 0 ${W} ${H + (axis ? B : 4)}`} className="hist" role="img" aria-label={`${label}: distribution of case cycle time in hours, ${vals.reduce((a, b) => a + b, 0)} cases`}>
    <defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--c2)" opacity=".35" /><line x1="0" y1="0" x2="0" y2="6" stroke="var(--c2)" strokeWidth="3" /></pattern></defs>
    <text x={L} y={11} className="hl">{label}</text>
    {[0, max].map((v) => <text key={v} x={L - 5} y={v ? 22 : H} textAnchor="end" className="ax">{v}</text>)}
    <line x1={L} y1={H} x2={W - 6} y2={H} className="axl" />
    {vals.map((v, i) => { const h = (v / max) * (H - 20); const t = `${label}: ${v} cases between ${fmt(hist.edges[i], 0)} and ${fmt(hist.edges[i + 1], 0)} h`;
      return <rect key={i} x={L + i * bw + 1.5} y={H - h} width={bw - 3} height={Math.max(h, v ? 2 : 0)} className={`bar ${cls}`} tabIndex={v ? 0 : -1} aria-label={t} onMouseEnter={() => setTip(t)} onFocus={() => setTip(t)} onMouseLeave={() => setTip(null)} onBlur={() => setTip(null)} />; })}
    {axis && hist.edges.filter((_: number, i: number) => i % 2 === 0).map((e: number, i: number) => <text key={i} x={L + i * 2 * bw} y={H + 14} textAnchor="middle" className="ax">{fmt(e, 0)}</text>)}
  </svg>;
  return <div className="mh">{panel(hist.a, labelA, "a", false)}{panel(hist.b, labelB, "b", true)}
    <div className="mh-foot"><span className="ax">Case cycle time (hours) · same bins and same vertical scale in both panels{kindB === "estimated" ? " · hatched = estimated" : ""}</span><span className="tip" role="status">{tip ?? "\u00a0"}</span></div>
    <DataTable caption="Cases per cycle-time bin" cols={["From (h)", "To (h)", labelA, labelB]} rows={hist.a.map((v: number, i: number) => [fmt(hist.edges[i], 1), fmt(hist.edges[i + 1], 1), v, hist.b[i]])} /></div>;
}

/** One case on a time axis: segment length is the elapsed wait before each event. */
export function TraceTimeline({ events, focus }: { events: any[]; focus?: string }) {
  const total = events.reduce((s, e) => s + (e.wait_h || 0), 0) || 1;
  return <div className="tl" role="img" aria-label={`Case timeline, ${fmt(total)} hours from first to last event`}>{events.slice(1).map((e, i) => <div key={i} className={`tl-seg ${e.wait_h / total > 0.3 ? "long" : ""} ${e.activity === focus ? "foc" : ""}`} style={{ flexGrow: Math.max(e.wait_h, total * 0.012) }} title={`${fmt(e.wait_h)} h before ${e.activity}`}><span>{e.wait_h / total > 0.12 ? `${fmt(e.wait_h)} h` : ""}</span></div>)}</div>;
}

/** Two five-number summaries on one axis. Whiskers are min and max; the box is the middle half. */
export function BoxPair({ a, b, labelA, labelB, unit }: { a: any; b: any; labelA: string; labelB: string; unit: string }) {
  if (!a || !b) return null;
  const W = 560, L = 118, R = 10, lo = Math.min(a.min, b.min), hi = Math.max(a.max, b.max), sc = (v: number) => L + ((v - lo) / (hi - lo || 1)) * (W - L - R);
  const row = (d: any, y: number, cls: string, label: string) => <g aria-label={`${label}: minimum ${fmt(d.min)}, lower quartile ${fmt(d.q1)}, median ${fmt(d.median)}, upper quartile ${fmt(d.q3)}, maximum ${fmt(d.max)} ${unit}`} role="img">
    <text x={0} y={y + 4} className="hl">{label}</text><line x1={sc(d.min)} x2={sc(d.max)} y1={y} y2={y} className="axl" strokeWidth="2" />
    <line x1={sc(d.min)} x2={sc(d.min)} y1={y - 7} y2={y + 7} className="axl" strokeWidth="2" /><line x1={sc(d.max)} x2={sc(d.max)} y1={y - 7} y2={y + 7} className="axl" strokeWidth="2" />
    <rect x={sc(d.q1)} y={y - 11} width={Math.max(3, sc(d.q3) - sc(d.q1))} height={22} className={`bar ${cls}`} /><line x1={sc(d.median)} x2={sc(d.median)} y1={y - 13} y2={y + 13} stroke="var(--text)" strokeWidth="3" />
    <text x={sc(d.median)} y={y - 17} textAnchor="middle" className="ax">{fmt(d.median)}</text></g>;
  return <div className="mh"><svg viewBox={`0 0 ${W} 112`} className="hist" role="group" aria-label={`Box plots on one axis, ${unit}`}>
    <defs><pattern id="hatchb" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--c2)" opacity=".35" /><line x1="0" y1="0" x2="0" y2="6" stroke="var(--c2)" strokeWidth="3" /></pattern></defs>
    {row(a, 30, "a", labelA)}{row(b, 72, "bx", labelB)}<line x1={L} x2={W - R} y1={94} y2={94} className="axl" />
    {[0, 0.25, 0.5, 0.75, 1].map((t) => <text key={t} x={L + t * (W - L - R)} y={108} textAnchor="middle" className="ax">{fmt(lo + t * (hi - lo), 0)}</text>)}</svg>
    <DataTable caption={`Five-number summary (${unit})`} cols={["", "Min", "Q1", "Median", "Q3", "Max", "Cases"]} rows={[[labelA, a.min, a.q1, a.median, a.q3, a.max, a.n], [labelB, b.min, b.q1, b.median, b.q3, b.max, b.n]]} /></div>;
}

const SYM: Record<string, [string, string]> = { seq: ["→", "in this order"], xor: ["×", "one of"], and: ["∧", "all, in any order"], loop: ["↺", "repeat"], opt: ["?", "optional"] };
/** A process tree as nested blocks; operators are named in words as well as symbols. */
export function TreeView({ node }: { node: any }): JSX.Element {
  if (!node) return <span />;
  if (node.act) return <span className="tv-act">{node.act}</span>;
  if (node.tau) return <span className="tv-tau" title="Nothing happens on this branch">skip</span>;
  const [sym, word] = SYM[node.op] ?? ["?", node.op];
  return <span className={`tv tv-${node.op}`}><span className="tv-op"><span aria-hidden="true">{sym}</span> {word}</span>{node.children.map((k: any, i: number) => <TreeView key={i} node={k} />)}</span>;
}
