import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, setAuth, setPresenter } from "./api";
import { Conformance, Decision, Evidence, Investigate, MapPage, Runs, Settings, Sources } from "./pages";
import { applyPrefs, contrast, DEFAULT_PREFS, deriveTokens, isHex, loadLocalPrefs, PRESETS, resolveScheme, saveLocalPrefs, validatePrefs, type Prefs } from "./theme";
import { Ctx, Dialog, Seg, State, Tag, Toasts, type Sel, type Store } from "./ui";

const NAV: [string, string, string][] = [["decision", "Decision lab", "◎"], ["investigate", "Investigate", "✦"], ["map", "Process map", "⇢"], ["conformance", "Conformance", "☑"], ["sources", "Import & connect", "⇪"], ["runs", "Saved runs", "▤"], ["evidence", "Evidence & review", "§"], ["settings", "Settings", "⚙"]];
const pageFromHash = () => { const p = location.hash.replace("#/", ""); return NAV.some((n) => n[0] === p) ? p : "decision"; };

export default function App() {
  const [token, setToken] = useState<string | null>(() => { try { return sessionStorage.getItem("fm.token"); } catch { return null; } });
  const [me, setMe] = useState<any>(null);
  const [bootErr, setBootErr] = useState<any>(null);
  const [wsId, setWsIdRaw] = useState<string>(() => { try { return sessionStorage.getItem("fm.ws") || ""; } catch { return ""; } });
  const [ws, setWs] = useState<any>(null);
  const [runId, setRunIdRaw] = useState<string | null>(() => { try { return sessionStorage.getItem("fm.run"); } catch { return null; } });
  const [run, setRun] = useState<any>(null);
  const [runLoading, setRunLoading] = useState(false);
  const [runError, setRunError] = useState<any>(null);
  const [sel, setSel] = useState<Sel>({ type: "run" });
  const [page, setPage] = useState(pageFromHash);
  const [toasts, setToasts] = useState<{ id: number; text: string; bad?: boolean }[]>([]);
  const [presenter, setPres] = useState(false);
  const [studio, setStudio] = useState(false);
  const [ask, setAsk] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const [prefs, setPrefs] = useState<Prefs>(() => loadLocalPrefs() ?? DEFAULT_PREFS);
  const [personal, setPersonal] = useState<boolean>(() => !!loadLocalPrefs());
  setAuth(token); setPresenter(presenter);

  const toast = useCallback((text: string, bad?: boolean) => { const id = Date.now() + Math.random(); setToasts((t) => [...t, { id, text, bad }]); setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000); }, []);
  useEffect(() => { applyPrefs(prefs); }, [prefs]);
  useEffect(() => { const mq = matchMedia("(prefers-color-scheme: dark)"); const f = () => applyPrefs(prefs); mq.addEventListener("change", f); return () => mq.removeEventListener("change", f); }, [prefs]);
  useEffect(() => { const h = () => setPage(pageFromHash()); const on = () => setOnline(true), off = () => setOnline(false); window.addEventListener("hashchange", h); window.addEventListener("online", on); window.addEventListener("offline", off); return () => { window.removeEventListener("hashchange", h); window.removeEventListener("online", on); window.removeEventListener("offline", off); }; }, []);

  const signOut = useCallback(() => { try { sessionStorage.clear(); } catch { /* ignore */ } setToken(null); setMe(null); setWs(null); setRun(null); setRunIdRaw(null); setWsIdRaw(""); }, []);
  const reloadMe = useCallback(async () => {
    if (!token) return;
    try {
      setAuth(token); const m = await api("/me"); setMe(m); setBootErr(null);
      if (!m.workspaces.some((w: any) => w.id === wsId)) setWsIdRaw(m.workspaces[0]?.id ?? "");
      if (!loadLocalPrefs() && m.prefs && validatePrefs(m.prefs).ok) { setPrefs(m.prefs); setPersonal(true); }
    } catch (e: any) { if (e instanceof ApiError && e.status === 401) signOut(); else setBootErr(e); }
  }, [token, wsId, signOut]);
  useEffect(() => { reloadMe(); }, [token]); // eslint-disable-line
  useEffect(() => { if (!token || !wsId) { setWs(null); return; } try { sessionStorage.setItem("fm.ws", wsId); } catch { /* ignore */ } api(`/ws/${wsId}`).then((w) => { setWs(w); if (!personal && w.default_theme && validatePrefs(w.default_theme).ok) setPrefs(w.default_theme); }, setBootErr); }, [token, wsId, me]); // eslint-disable-line

  const loadRun = useCallback(async (quiet?: boolean) => {
    if (!wsId || !token) return;
    try {
      let id = runId;
      if (!id) { const rs = await api(`/ws/${wsId}/runs`); id = rs.find((r: any) => r.status === "succeeded")?.id ?? rs[0]?.id ?? null; if (id) setRunIdRaw(id); }
      if (!id) { setRun(null); return; }
      if (!quiet) setRunLoading(true);
      setRun(await api(`/ws/${wsId}/runs/${id}`)); setRunError(null);
    } catch (e: any) { if (e instanceof ApiError && e.status === 404) { setRunIdRaw(null); setRun(null); } else setRunError(e); } finally { setRunLoading(false); }
  }, [wsId, runId, token]);
  useEffect(() => { loadRun(); }, [wsId, runId, presenter, token]); // eslint-disable-line
  const setRunId = useCallback((id: string | null) => { setRunIdRaw(id); setSel({ type: "run" }); try { id ? sessionStorage.setItem("fm.run", id) : sessionStorage.removeItem("fm.run"); } catch { /* ignore */ } }, []);
  const setWsId = useCallback((id: string) => { setWsIdRaw(id); setRunIdRaw(null); setRun(null); setSel({ type: "run" }); try { sessionStorage.removeItem("fm.run"); } catch { /* ignore */ } }, []);
  const go = useCallback((p: string) => { location.hash = "#/" + p; }, []);

  const savePrefs = useCallback((p: Prefs | null) => {
    if (p) { setPrefs(p); setPersonal(true); saveLocalPrefs(p); if (token) api("/me/prefs", { method: "PUT", body: p }).catch(() => toast("Saved on this device only; the server could not be reached.", true)); }
    else { saveLocalPrefs(null); setPersonal(false); const d = ws?.default_theme && validatePrefs(ws.default_theme).ok ? ws.default_theme : DEFAULT_PREFS; setPrefs(d); if (token) api("/me/prefs", { method: "DELETE" }).catch(() => {}); }
  }, [token, ws, toast]);

  if (!token) return <><Landing onToken={(t) => { try { sessionStorage.setItem("fm.token", t.token); if (t.run_id) sessionStorage.setItem("fm.run", t.run_id); } catch { /* ignore */ } if (t.run_id) setRunIdRaw(t.run_id); if (t.workspace_id) setWsIdRaw(t.workspace_id); setToken(t.token); }} openStudio={() => setStudio(true)} />{studio && <ThemeStudio prefs={prefs} personal={personal} preview={setPrefs} save={savePrefs} close={() => setStudio(false)} toast={toast} />}<Toasts items={toasts} /></>;
  if (bootErr && !me) return <div className="center"><State kind={bootErr.status === 0 ? "offline" : "error"} title="FLOWMIND could not start" onRetry={reloadMe}>{bootErr.message}</State></div>;
  if (!me || (wsId && !ws)) return <div className="center"><State kind="loading" title="Loading workspace" /></div>;
  const role = ws?.role ?? "viewer";
  const rank = ({ viewer: 1, presenter: 1, analyst: 2, reviewer: 3, admin: 4 } as any)[role];
  const store: Store = { token, me, ws, wsId, setWsId, reloadMe, runId, setRunId, run, reloadRun: () => loadRun(true), runLoading, runError, sel, setSel, go, page, toast, presenter: presenter || role === "presenter", canWrite: rank >= 2 && !presenter, canReview: rank >= 3 && !presenter, isAdmin: rank >= 4 && !presenter, signOut };
  const Page = { decision: Decision, investigate: Investigate, map: MapPage, conformance: Conformance, sources: Sources, runs: Runs, evidence: Evidence, settings: Settings }[page] as any;
  return <Ctx.Provider value={store}>
    <a className="skip" href="#main">Skip to content</a>
    <div className={`shell ${ask ? "with-ask" : ""}`}>
      <header className="top">
        <div className="brand"><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="5" cy="13" r="3" fill="var(--accent-text)" /><circle cx="21" cy="13" r="3" fill="var(--accent-text)" /><path d="M8 13h10M19 10C16 2 9 2 6.5 10" fill="none" stroke="var(--accent-text)" strokeWidth="2" strokeDasharray="0" /></svg><b>FLOWMIND</b><span className="hide-s">change laboratory</span></div>
        <label className="wsw"><span className="sr">Workspace</span><select value={wsId} onChange={(e) => e.target.value === "__new" ? (async () => { const name = prompt("Name for the new, empty workspace"); if (!name) return; try { const w = await api("/workspaces", { body: { name } }); await reloadMe(); setWsId(w.id); toast("Empty workspace created. No sample data was added."); } catch (er: any) { toast(er.message, true); } })() : setWsId(e.target.value)}>
          {me.workspaces.map((w: any) => <option key={w.id} value={w.id}>{w.name}{w.kind === "demo" ? " (demo)" : ""}</option>)}<option value="__new">+ New empty workspace…</option></select></label>
        {ws && <span className={`chip mode-${ws.mode}`} title="Workspace mode. Change it in Settings.">{ws.mode === "offline" ? "⏻ Offline" : ws.mode === "assisted" ? "◐ Assisted" : "⚙ Bounded automation"}</span>}
        {ws?.kind === "demo" && <span className="chip">Synthetic demo data</span>}
        <span className="grow" />
        <button className={`btn ghost ${presenter ? "on" : ""}`} aria-pressed={presenter} onClick={() => setPres(!presenter)} title="Hides case identifiers, timestamps and source details at the server">▣ <span className="hide-s">Presenter view</span></button>
        <button className="btn ghost" aria-pressed={ask} onClick={() => setAsk(!ask)}>? <span className="hide-s">Ask</span></button>
        <button className="btn ghost" onClick={() => setStudio(true)} aria-haspopup="dialog">◑ <span className="hide-s">Appearance</span></button>
      </header>
      <nav className="nav" aria-label="Sections">{NAV.map(([id, label, ic]) => <a key={id} href={`#/${id}`} aria-current={page === id ? "page" : undefined}><span aria-hidden="true" className="nic">{ic}</span><span>{label}</span></a>)}</nav>
      <main id="main" tabIndex={-1}>
        {!online && <State kind="offline" title="You are offline">Showing the last loaded data. Changes will fail until the connection returns.</State>}
        {presenter && <State kind="partial" title="Presenter view">Case identifiers, timestamps, resources and source details are removed by the server, not just hidden.</State>}
        {ws ? <Page /> : <State kind="empty" title="No workspace yet">Create an empty workspace from the switcher above.</State>}
      </main>
      {ask && <AskPanel close={() => setAsk(false)} />}
    </div>
    {studio && <ThemeStudio prefs={prefs} personal={personal} preview={setPrefs} save={savePrefs} close={() => setStudio(false)} toast={toast} wsDefault={ws?.default_theme} setWsDefault={store.isAdmin ? async (p) => { try { setWs({ ...ws, ...(await api(`/ws/${wsId}`, { method: "PATCH", body: { default_theme: p } })) }); toast("Workspace default appearance updated."); } catch (e: any) { toast(e.message, true); } } : undefined} />}
    <Toasts items={toasts} />
  </Ctx.Provider>;
}

function Landing({ onToken, openStudio }: { onToken: (t: any) => void; openStudio: () => void }) {
  const [busy, setBusy] = useState(false); const [err, setErr] = useState<string | null>(null); const [tok, setTok] = useState("");
  const demo = async () => { setBusy(true); setErr(null); try { onToken(await api("/demo/session", { method: "POST" })); } catch (e: any) { setErr(e.message); setBusy(false); } };
  return <div className="landing"><div className="landing-in">
    <p className="eyebrow">FLOWMIND · process change laboratory</p>
    <h1>Orders keep looping through approval. Would shortening the loop help?</h1>
    <p className="lede">Pick the costly path, compare like with like, change one assumption, and take a one-page brief to the meeting. Observed numbers and estimates are never mixed.</p>
    <div className="row wrap"><button className="btn primary lg" onClick={demo} disabled={busy}>{busy ? "Preparing a private demo…" : "Open the demo"}</button><button className="btn ghost" onClick={openStudio}>◑ Appearance</button></div>
    <p className="sub">The demo creates a private workspace with 100 synthetic orders, loaded through the same import and analysis code as your own files. It expires after 24 hours.</p>
    {err && <State kind="error" title="The demo could not start" onRetry={demo}>{err}</State>}
    <form className="signin" onSubmit={async (e) => { e.preventDefault(); setErr(null); setAuth(tok.trim()); try { await api("/me"); onToken({ token: tok.trim() }); } catch (er: any) { setAuth(null); setErr(er.status === 401 ? "That access token was not recognised." : er.message); } }}>
      <label htmlFor="tok">Have an access token? Sign in to your workspace</label><div className="row"><input id="tok" type="password" autoComplete="off" value={tok} onChange={(e) => setTok(e.target.value)} placeholder="fm_…" /><button className="btn" disabled={!tok.trim()}>Sign in</button></div></form>
  </div></div>;
}

function ThemeStudio({ prefs, personal, preview, save, close, toast, wsDefault, setWsDefault }: { prefs: Prefs; personal: boolean; preview: (p: Prefs) => void; save: (p: Prefs | null) => void; close: () => void; toast: (t: string, bad?: boolean) => void; wsDefault?: any; setWsDefault?: (p: Prefs) => void }) {
  const saved = useRef(prefs); const [hist, setHist] = useState<Prefs[]>([]); const [accent, setAccent] = useState(prefs.accent ?? ""); const [msg, setMsg] = useState<string | null>(null);
  const dirty = JSON.stringify(prefs) !== JSON.stringify(saved.current);
  const set = (patch: Partial<Prefs>) => { setHist((h) => [...h.slice(-19), prefs]); preview({ ...prefs, ...patch }); };
  const sysDark = matchMedia("(prefers-color-scheme: dark)").matches;
  const scheme = resolveScheme(prefs, sysDark);
  const accentInfo = useMemo(() => { if (!accent) return null; if (!isHex(accent)) return { ok: false, text: "Enter a colour as #RRGGBB." }; const t = deriveTokens({ ...prefs, accent }, scheme); const adj = t["--accent-text"].toLowerCase() !== accent.toLowerCase(); return { ok: true, text: adj ? `Accepted. Text uses ${t["--accent-text"]} to reach ${contrast(t["--accent-text"], t["--surface"]).toFixed(1)}:1 on surfaces.` : `Accepted. ${contrast(accent, t["--surface"]).toFixed(1)}:1 on surfaces.` }; }, [accent, prefs, scheme]);
  const cancel = () => { if (dirty) preview(saved.current); close(); };
  return <Dialog title="Appearance studio" onClose={cancel} side>
    <div className="studio">
      {dirty && <State kind="partial" title="Previewing — not saved yet">Your work on the page is untouched. Keep the preview or discard it.</State>}
      <div className="field"><span className="field-l">Preset</span><div className="presets" role="radiogroup" aria-label="Theme preset">{PRESETS.map((p) => { const t = deriveTokens({ ...prefs, preset: p.id, accent: null }, scheme); return <button key={p.id} role="radio" aria-checked={prefs.preset === p.id} className={`preset ${prefs.preset === p.id ? "on" : ""}`} onClick={() => set({ preset: p.id })}>
        <span className="sw" style={{ background: t["--bg"], borderRadius: p.radius }}><i style={{ background: t["--surface"], borderRadius: Math.min(p.radius, 6) }}><b style={{ background: t["--text"] }} /><b style={{ background: t["--accent"], width: "45%" }} /></i></span><span className="pn2">{p.name}{prefs.preset === p.id ? " ✓" : ""}</span><span className="sub">{p.note}</span></button>; })}</div></div>
      <Seg label="Colour mode" value={prefs.scheme} options={[["system", "System"], ["light", "Light"], ["dark", "Dark"]]} onChange={(v) => set({ scheme: v })} />
      <Seg label="Contrast" value={prefs.contrast} options={[["normal", "Standard"], ["high", "High"]]} onChange={(v) => set({ contrast: v })} />
      <Seg label="Density" value={prefs.density} options={[["compact", "Compact"], ["comfortable", "Comfortable"], ["spacious", "Spacious"]]} onChange={(v) => set({ density: v })} />
      <Seg label="Motion" value={prefs.motion} options={[["full", "Full"], ["reduced", "Reduced"], ["off", "Off"]]} onChange={(v) => set({ motion: v })} />
      <div className="field"><label className="field-l" htmlFor="ts">Text size: {Math.round(prefs.typeScale * 100)}%</label><input id="ts" type="range" min="0.85" max="1.3" step="0.05" value={prefs.typeScale} onChange={(e) => set({ typeScale: Number(e.target.value) })} /></div>
      <div className="field"><label className="field-l" htmlFor="ac">Custom accent</label><div className="row"><input id="ac" value={accent} placeholder="#RRGGBB or empty" onChange={(e) => { const v = e.target.value.trim(); setAccent(v); if (v === "") set({ accent: null }); else if (isHex(v)) set({ accent: v }); }} aria-describedby="ach" aria-invalid={accentInfo ? !accentInfo.ok : undefined} /><input type="color" aria-label="Pick accent colour" value={isHex(accent) ? accent : "#888888"} onChange={(e) => { setAccent(e.target.value); set({ accent: e.target.value }); }} /></div><p id="ach" className={`sub ${accentInfo && !accentInfo.ok ? "bad" : ""}`}>{accentInfo?.text ?? "Using the preset accent."}</p></div>
      <div className="sample"><span className="sub">Sample</span><div className="row wrap"><Tag kind="observed" /><Tag kind="calculated" /><Tag kind="estimated" /><button className="btn primary sm">Primary</button><button className="btn sm">Secondary</button><a href="#/decision" onClick={(e) => e.preventDefault()}>Link</a></div><div className="row">{["--c1", "--c2", "--c3", "--c4", "--c5"].map((c) => <i key={c} className="dot" style={{ background: `var(${c})` }} title={`Chart colour ${c}`} />)}<code>code 0123</code></div></div>
      <div className="row wrap"><button className="btn primary" onClick={() => { save(prefs); saved.current = prefs; setHist([]); toast("Appearance saved for you."); }} disabled={!dirty && personal}>Keep</button>
        <button className="btn" onClick={() => { const h = [...hist]; const p = h.pop(); if (p) { setHist(h); preview(p); setAccent(p.accent ?? ""); } }} disabled={!hist.length}>Undo</button>
        <button className="btn" onClick={() => { preview(saved.current); setHist([]); setAccent(saved.current.accent ?? ""); }} disabled={!dirty}>Discard preview</button>
        <button className="btn" onClick={() => { save(null); setHist([]); setAccent(""); toast("Reset to the workspace default."); close(); }}>Reset to {wsDefault ? "workspace default" : "default"}</button></div>
      <div className="row wrap"><button className="btn sm" onClick={() => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(prefs, null, 2)], { type: "application/json" })); a.download = "flowmind-theme.json"; a.click(); }}>Export JSON</button>
        <label className="btn sm">Import JSON<input type="file" accept="application/json,.json" className="sr" onChange={async (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (!f) return; if (f.size > 4096) { setMsg("That file is too large to be a theme."); return; } try { const r = validatePrefs(JSON.parse(await f.text())); if (r.ok) { set(r.prefs); setAccent(r.prefs.accent ?? ""); setMsg("Imported as a preview. Keep it to save."); } else setMsg("Import refused: " + r.error); } catch { setMsg("Import refused: not valid JSON."); } }} /></label>
        {setWsDefault && <button className="btn sm" onClick={() => setWsDefault(prefs)}>Set as workspace default</button>}</div>
      {msg && <p className="sub" role="status">{msg}</p>}
      <p className="sub">Your own choice wins over the workspace default. Switching appearance never reloads the page or interrupts a run.</p>
    </div></Dialog>;
}

function AskPanel({ close }: { close: () => void }) {
  const s = useStoreSafe(); const { run, sel, wsId, ws, toast, setSel, go } = s;
  const type = sel.type === "node" ? "run" : sel.type;
  const [sugg, setSugg] = useState<any[]>([]); const [log, setLog] = useState<any[]>([]); const [busy, setBusy] = useState(false);
  useEffect(() => { api(`/ws/${wsId}/ask/suggestions?type=${type}`).then(setSugg, () => setSugg([])); }, [wsId, type]);
  const askQ = async (q: any) => { if (!run) return; setBusy(true); try { const a = await api(`/ws/${wsId}/ask`, { body: { run_id: run.id, record: { type: sel.type, id: sel.id }, intent: q.intent } }); setLog((l) => [...l, { q: q.label, a }]); } catch (e: any) { setLog((l) => [...l, { q: q.label, a: { text: e.message, kind: "error", evidence: [] } }]); } setBusy(false); };
  const open = (e: any) => { if (e.kind === "variant" || e.kind === "edge" || e.kind === "case") { setSel({ type: e.kind, id: e.id }); go("map"); } else if (e.kind === "cohorts" || e.kind === "simulation" || e.kind === "rework") go("decision"); else if (e.kind === "model") go("conformance"); else go("runs"); };
  return <aside className="ask" aria-label="Ask panel"><header className="card-h"><h2>Ask about {type === "run" ? "this run" : `this ${type}`}</h2><button className="btn ghost icon" aria-label="Close Ask panel" onClick={close}>✕</button></header>
    {!run?.result || run.result.partial ? <State kind="empty" title="No finished run selected">Answers are built from a run's evidence.</State> : <>
      <p className="sub">Answers come from this run's stored evidence. {ws.mode === "offline" ? "Offline mode: no model is called and no change can be proposed here." : "Changes are only proposed, with a preview."}</p>
      <div className="col">{sugg.map((q) => <button key={q.intent} className="btn sugg" disabled={busy} onClick={() => askQ(q)}>{q.label}</button>)}</div>
      <div className="asklog" aria-live="polite">{log.map((x, i) => <div key={i} className="qa"><p className="q">{x.q}</p><p>{x.a.text}</p>{x.a.kind !== "error" && <Tag kind={x.a.kind} />}
        {x.a.evidence?.length > 0 && <p className="ev">Evidence: {x.a.evidence.map((e: any, j: number) => <button key={j} className="link" onClick={() => open(e)}>{e.kind}{e.id ? ` ${String(e.id).replace("\u001f", " → ").slice(0, 28)}` : ""}</button>)}</p>}
        {x.a.unavailable && <State kind="denied" title="Not available">{x.a.unavailable}</State>}
        {x.a.proposal && <div className="diff"><strong>Preview of the change</strong><p className="sub">{x.a.proposal.preview.target}</p><pre>before: {JSON.stringify(x.a.proposal.preview.before)}{"\n"}after:  {JSON.stringify(x.a.proposal.preview.after)}</pre>
          <button className="btn sm primary" onClick={async () => { try { const a = await api(`/ws/${wsId}/ask/propose`, { body: { kind: x.a.proposal.kind, payload: x.a.proposal.payload } }); toast(a.status === "applied" ? "Applied under workspace policy. You can undo it in Evidence & review." : "Proposal created. It needs approval in Evidence & review."); } catch (e: any) { toast(e.message, true); } }}>Create proposal</button></div>}</div>)}</div></>}
  </aside>;
}
import { useStore as useStoreSafe } from "./ui";
