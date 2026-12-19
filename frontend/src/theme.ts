// Appearance system: six presets, each in light and dark, expressed only as semantic tokens.
// Every colour that carries text is pushed to its contrast target by ensure(); see theme.test.ts.

export type Prefs = {
  version: 1;
  preset: PresetId;
  scheme: "light" | "dark" | "system";
  contrast: "normal" | "high";
  density: "compact" | "comfortable" | "spacious";
  motion: "full" | "reduced" | "off";
  typeScale: number;
  accent: string | null;
};
export type PresetId = "neural-nexus" | "porcelain" | "blueprint" | "copper-atelier" | "orchid" | "field-notes";

export const PRESETS: { id: PresetId; name: string; native: "light" | "dark"; canvas: string; surface: string; text: string; accent: string; radius: number; head: string; deco: string; note: string }[] = [
  { id: "neural-nexus", name: "Neural Nexus", native: "dark", canvas: "#0B1120", surface: "#151F35", text: "#EEF4FF", accent: "#81E6D9", radius: 10, head: "ui", deco: "none", note: "Ink navy, luminous paths" },
  { id: "porcelain", name: "Porcelain", native: "light", canvas: "#F4F5F8", surface: "#FFFFFF", text: "#19273A", accent: "#2949B5", radius: 8, head: "editorial", deco: "none", note: "White planes, cobalt rules" },
  { id: "blueprint", name: "Blueprint", native: "dark", canvas: "#062B46", surface: "#103B59", text: "#F2FAFF", accent: "#80DEFF", radius: 0, head: "mono", deco: "grid", note: "Technical grid, square corners" },
  { id: "copper-atelier", name: "Copper Atelier", native: "light", canvas: "#F8F0E5", surface: "#FFFBF5", text: "#36241B", accent: "#993D18", radius: 4, head: "serif", deco: "rules", note: "Warm paper, serif titles" },
  { id: "orchid", name: "Orchid", native: "dark", canvas: "#211633", surface: "#32244A", text: "#FCF6FF", accent: "#E4B6FF", radius: 16, head: "ui", deco: "halo", note: "Plum surfaces, soft focus" },
  { id: "field-notes", name: "Field Notes", native: "light", canvas: "#EAF2EB", surface: "#FAFFFA", text: "#16392E", accent: "#086149", radius: 6, head: "ui", deco: "contour", note: "Sage canvas, forest ink" },
];

export const DEFAULT_PREFS: Prefs = { version: 1, preset: "field-notes", scheme: "system", contrast: "normal", density: "comfortable", motion: "full", typeScale: 1, accent: null };

type RGB = [number, number, number];
export const hexToRgb = (h: string): RGB => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as RGB;
export const rgbToHex = (c: RGB) => "#" + c.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("");
const lin = (v: number) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); };
export const luminance = (h: string) => { const [r, g, b] = hexToRgb(h); return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b); };
export const contrast = (a: string, b: string) => { const x = luminance(a), y = luminance(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
export const mix = (a: string, b: string, t: number) => { const x = hexToRgb(a), y = hexToRgb(b); return rgbToHex([0, 1, 2].map((i) => x[i] + (y[i] - x[i]) * t) as RGB); };

function toHsl(h: string): [number, number, number] {
  const [r, g, b] = hexToRgb(h).map((v) => v / 255);
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, d = mx - mn;
  if (!d) return [0, 0, l];
  const s = d / (1 - Math.abs(2 * l - 1));
  const hh = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [(hh * 60 + 360) % 360, s, l];
}
function fromHsl(h: number, s: number, l: number): string {
  const c = (1 - Math.abs(2 * l - 1)) * s, x = c * (1 - Math.abs(((h / 60) % 2) - 1)), m = l - c / 2;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x] : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return rgbToHex([(r + m) * 255, (g + m) * 255, (b + m) * 255]);
}
/** Move fg away from bg in lightness until the WCAG ratio is met. */
export function ensure(fg: string, bg: string, ratio: number): string {
  if (contrast(fg, bg) >= ratio) return fg;
  const [h, s, l] = toHsl(fg);
  const dir = luminance(bg) > 0.4 ? -1 : 1;
  for (let i = 1; i <= 100; i++) {
    const c = fromHsl(h, s, Math.max(0, Math.min(1, l + dir * i * 0.01)));
    if (contrast(c, bg) >= ratio) return c;
  }
  return dir < 0 ? "#000000" : "#ffffff";
}
const ensureAll = (fg: string, bgs: string[], r: number) => bgs.reduce((c, bg) => ensure(c, bg, r), bgs.reduce((c, bg) => ensure(c, bg, r), fg));

export const isHex = (v: unknown): v is string => typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v);

export function validatePrefs(raw: unknown): { ok: true; prefs: Prefs } | { ok: false; error: string } {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return { ok: false, error: "Not a theme object." };
  const o = raw as Record<string, unknown>;
  const keys = ["version", "preset", "scheme", "contrast", "density", "motion", "typeScale", "accent"];
  const extra = Object.keys(o).filter((k) => !keys.includes(k));
  if (extra.length) return { ok: false, error: `Unknown field: ${extra[0]}` };
  if (o.version !== 1) return { ok: false, error: "Unsupported theme version (expected 1)." };
  if (!PRESETS.some((p) => p.id === o.preset)) return { ok: false, error: "Unknown preset." };
  if (!["light", "dark", "system"].includes(o.scheme as string)) return { ok: false, error: "scheme must be light, dark or system." };
  if (!["normal", "high"].includes(o.contrast as string)) return { ok: false, error: "contrast must be normal or high." };
  if (!["compact", "comfortable", "spacious"].includes(o.density as string)) return { ok: false, error: "density is invalid." };
  if (!["full", "reduced", "off"].includes(o.motion as string)) return { ok: false, error: "motion is invalid." };
  if (typeof o.typeScale !== "number" || !(o.typeScale >= 0.85 && o.typeScale <= 1.3)) return { ok: false, error: "typeScale must be between 0.85 and 1.3." };
  if (o.accent !== null && !isHex(o.accent)) return { ok: false, error: "accent must be null or a #RRGGBB colour." };
  return { ok: true, prefs: o as unknown as Prefs };
}

export function resolveScheme(p: Prefs, systemDark: boolean): "light" | "dark" {
  return p.scheme === "system" ? (systemDark ? "dark" : "light") : p.scheme;
}

export function deriveTokens(p: Prefs, scheme: "light" | "dark"): Record<string, string> {
  const ps = PRESETS.find((x) => x.id === p.preset) ?? PRESETS[5];
  let { canvas, surface, text, accent } = ps;
  if (scheme !== ps.native) {
    const [ch, cs] = toHsl(ps.canvas), [ah, as] = toHsl(ps.accent), [th] = toHsl(ps.text);
    if (scheme === "dark") {
      canvas = fromHsl(ch, Math.min(cs, 0.35), 0.085); surface = fromHsl(ch, Math.min(cs, 0.3), 0.135);
      text = fromHsl(th, 0.18, 0.94); accent = fromHsl(ah, Math.min(as, 0.75), 0.74);
    } else {
      canvas = fromHsl(ch, Math.min(cs, 0.3), 0.955); surface = fromHsl(ch, Math.min(cs, 0.25), 0.995);
      text = fromHsl(th, 0.42, 0.15); accent = fromHsl(ah, Math.min(as, 0.8), 0.34);
    }
  }
  if (p.accent && isHex(p.accent)) accent = p.accent.toLowerCase();
  const hc = p.contrast === "high";
  if (hc) { text = scheme === "dark" ? "#ffffff" : "#000000"; canvas = scheme === "dark" ? mix(canvas, "#000000", 0.6) : mix(canvas, "#ffffff", 0.6); surface = scheme === "dark" ? mix(surface, "#000000", 0.55) : "#ffffff"; }
  const tr = hc ? 7 : 4.5;
  const surface2 = mix(surface, text, 0.06);
  const bgs = [surface, canvas, surface2];
  const accentSoft = mix(surface, accent, scheme === "dark" ? 0.2 : 0.13);
  const accentText = ensureAll(accent, [...bgs, accentSoft], tr);
  const accentFill = ensure(accent, surface, 3);
  const onA = contrast("#ffffff", accentFill) >= contrast("#0b0f14", accentFill) ? "#ffffff" : "#0b0f14";
  const accentFill2 = ensure(accentFill, onA, tr);
  const soft = (c: string) => mix(surface, c, scheme === "dark" ? 0.22 : 0.14);
  // Status colours must stay legible on every tinted surface they can sit on, including their own tint.
  const hue = (h: number, s: number) => { let c = fromHsl(h, s, scheme === "dark" ? 0.68 : 0.36); for (let i = 0; i < 3; i++) c = ensureAll(c, [...bgs, accentSoft, soft(c)], tr); return c; };
  const warn = hue(32, 0.85), ok = hue(150, 0.6), danger = hue(4, 0.72), info = hue(215, 0.7);
  const t: Record<string, string> = {
    "--bg": canvas, "--surface": surface, "--surface-2": surface2, "--text": text,
    "--text-muted": ensureAll(mix(text, surface, hc ? 0.12 : 0.34), [...bgs, accentSoft, soft(warn)], tr),
    "--border": mix(surface, text, hc ? 0.6 : 0.2), "--border-strong": ensure(mix(surface, text, hc ? 0.85 : 0.45), surface, 3),
    "--accent": accentFill2, "--on-accent": onA, "--accent-text": accentText, "--accent-soft": accentSoft,
    "--warn": warn, "--warn-soft": soft(warn), "--ok": ok, "--ok-soft": soft(ok), "--danger": danger, "--danger-soft": soft(danger), "--info": info,
    "--c1": accentText, "--c2": warn, "--c3": info, "--c4": hue(285, 0.55), "--c5": hue(95, 0.5),
    "--focus": accentText, "--shadow": scheme === "dark" ? "0 1px 0 rgba(255,255,255,.04), 0 8px 24px rgba(0,0,0,.35)" : "0 1px 2px rgba(20,30,40,.06), 0 6px 18px rgba(20,30,40,.06)",
    "--radius": ps.radius + "px", "--radius-sm": Math.min(ps.radius, 6) + "px",
    "--font-head": ps.head === "serif" || ps.head === "editorial" ? 'Georgia, "Iowan Old Style", "Times New Roman", serif' : ps.head === "mono" ? 'ui-monospace, "SF Mono", Menlo, Consolas, monospace' : 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    "--head-weight": ps.head === "editorial" ? "500" : "650", "--head-track": ps.head === "mono" ? "0.02em" : ps.head === "editorial" ? "-0.01em" : "0",
    "--pad": p.density === "compact" ? "8px" : p.density === "spacious" ? "18px" : "13px",
    "--gap": p.density === "compact" ? "10px" : p.density === "spacious" ? "22px" : "16px",
    "--row": p.density === "compact" ? "30px" : p.density === "spacious" ? "46px" : "38px",
    "--dur": p.motion === "off" ? "0ms" : p.motion === "reduced" ? "80ms" : "200ms",
    "--deco": ps.deco === "grid" ? `linear-gradient(${mix(canvas, text, 0.07)} 1px, transparent 1px) 0 0/24px 24px, linear-gradient(90deg, ${mix(canvas, text, 0.07)} 1px, transparent 1px) 0 0/24px 24px`
      : ps.deco === "contour" ? `repeating-radial-gradient(circle at 12% -10%, transparent 0 38px, ${mix(canvas, text, 0.05)} 38px 39px)`
      : ps.deco === "halo" ? `radial-gradient(900px 420px at 85% -10%, ${mix(canvas, accent, 0.16)}, transparent 70%)` : "none",
    "--rule": ps.deco === "rules" ? `1px solid ${mix(surface, accent, 0.45)}` : "0 solid transparent",
    "--focus-ring": ps.id === "orchid" ? `0 0 0 3px ${surface}, 0 0 0 5px ${accentText}, 0 0 18px 4px ${mix(surface, accent, 0.5)}` : `0 0 0 2px ${surface}, 0 0 0 4px ${accentText}`,
  };
  return t;
}

export function applyPrefs(p: Prefs, cache = true) {
  const sysDark = typeof matchMedia !== "undefined" && matchMedia("(prefers-color-scheme: dark)").matches;
  const sysReduce = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const eff = { ...p, motion: p.motion === "full" && sysReduce ? ("reduced" as const) : p.motion };
  const scheme = resolveScheme(p, sysDark);
  const tokens = deriveTokens(eff, scheme);
  const root = document.documentElement;
  for (const [k, v] of Object.entries(tokens)) root.style.setProperty(k, v);
  root.style.fontSize = 16 * p.typeScale + "px";
  root.dataset.scheme = scheme; root.dataset.preset = p.preset; root.dataset.motion = eff.motion; root.dataset.contrast = p.contrast; root.dataset.density = p.density;
  root.style.colorScheme = scheme;
  if (cache) try { localStorage.setItem("fm.boot", JSON.stringify({ tokens, fontSize: root.style.fontSize, data: { ...root.dataset } })); } catch { /* storage unavailable */ }
  return tokens;
}

export const loadLocalPrefs = (): Prefs | null => { try { const r = validatePrefs(JSON.parse(localStorage.getItem("fm.prefs") || "null")); return r.ok ? r.prefs : null; } catch { return null; } };
export const saveLocalPrefs = (p: Prefs | null) => { try { p ? localStorage.setItem("fm.prefs", JSON.stringify(p)) : localStorage.removeItem("fm.prefs"); } catch { /* ignore */ } };
