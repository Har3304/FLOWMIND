export class ApiError extends Error { constructor(public status: number, msg: string) { super(msg); } }
let token: string | null = null;
let presenter = false;
export const setAuth = (t: string | null) => { token = t; };
export const setPresenter = (p: boolean) => { presenter = p; };
const headers = (extra: Record<string, string> = {}) => ({ ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(presenter ? { "X-Flowmind-View": "presenter" } : {}), ...extra });

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData; raw?: boolean; idem?: string } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/api" + path, { method: opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET"), headers: headers({ ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}), ...(opts.idem ? { "Idempotency-Key": opts.idem } : {}) }), body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined) });
  } catch { throw new ApiError(0, "The server can't be reached. Check your connection and retry."); }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: any) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ") : msg; } catch { /* not json */ }
    throw new ApiError(res.status, msg);
  }
  return (opts.raw ? res : res.json()) as T;
}

export async function download(path: string, filename: string) {
  const res = await api<Response>(path, { raw: true });
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export type RunEvent = { seq: number; type: string; payload: any; ts: string };
/** Server-sent events over fetch (so the bearer token is sent). Reconnects with Last-Event-ID and drops repeats by sequence. */
export function streamRun(ws: string, run: string, onEvent: (e: RunEvent) => void, onState: (s: "live" | "reconnecting" | "closed") => void) {
  let last = 0, stop = false, tries = 0;
  const ctl = new AbortController();
  (async () => {
    while (!stop) {
      try {
        const res = await fetch(`/api/ws/${ws}/runs/${run}/events`, { headers: headers(last ? { "Last-Event-ID": String(last) } : {}), signal: ctl.signal });
        if (!res.ok || !res.body) throw new Error("stream");
        onState("live"); tries = 0;
        const rd = res.body.getReader(); const dec = new TextDecoder(); let buf = ""; let idle = false;
        for (;;) {
          const { done, value } = await rd.read(); if (done) break;
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf("\n\n")) >= 0) {
            const block = buf.slice(0, i); buf = buf.slice(i + 2);
            if (block.startsWith("event: idle")) { idle = true; continue; }
            const data = block.split("\n").find((l) => l.startsWith("data: "));
            if (!data) continue;
            const ev = JSON.parse(data.slice(6)) as RunEvent;
            if (ev.seq > last) { last = ev.seq; onEvent(ev); }
          }
        }
        if (idle) { onState("closed"); return; }
      } catch { if (stop) return; }
      onState("reconnecting"); tries++;
      await new Promise((r) => setTimeout(r, Math.min(4000, 400 * tries)));
    }
  })();
  return () => { stop = true; ctl.abort(); };
}
