import { describe, expect, it } from "vitest";
import { contrast, deriveTokens, PRESETS, validatePrefs, type Prefs } from "./theme";

const base: Prefs = { version: 1, preset: "field-notes", scheme: "light", contrast: "normal", density: "comfortable", motion: "full", typeScale: 1, accent: null };
const TEXT = ["--text", "--text-muted", "--accent-text", "--warn", "--ok", "--danger", "--info", "--c4", "--c5"];
const BGS = ["--bg", "--surface", "--surface-2"];

describe("token contrast across every variant", () => {
  const rows: string[] = [];
  for (const ps of PRESETS) for (const scheme of ["light", "dark"] as const) for (const hc of ["normal", "high"] as const) for (const accent of [null, "#ff00aa", "#777777", "#ffff00"]) {
    it(`${ps.id} ${scheme} ${hc} accent=${accent}`, () => {
      const t = deriveTokens({ ...base, preset: ps.id, contrast: hc, accent }, scheme);
      const target = hc === "high" ? 7 : 4.5;
      let worst = 99;
      for (const fg of TEXT) for (const bg of BGS) { const c = contrast(t[fg], t[bg]); worst = Math.min(worst, c); expect(c, `${fg} on ${bg}`).toBeGreaterThanOrEqual(target - 0.01); }
      expect(contrast(t["--accent-text"], t["--accent-soft"])).toBeGreaterThanOrEqual(target - 0.01);
      for (const fg of ["--text", "--text-muted", "--warn", "--ok", "--danger"]) expect(contrast(t[fg], t["--accent-soft"]), `${fg} on accent-soft`).toBeGreaterThanOrEqual(target - 0.01);
      expect(contrast(t["--warn"], t["--warn-soft"]), "warn on its tint").toBeGreaterThanOrEqual(target - 0.01);
      expect(contrast(t["--on-accent"], t["--accent"])).toBeGreaterThanOrEqual(target - 0.01);
      expect(contrast(t["--border-strong"], t["--surface"])).toBeGreaterThanOrEqual(3 - 0.01);
      rows.push(`${ps.id},${scheme},${hc},${accent},${worst.toFixed(2)}`);
    });
  }
  it("native variants keep the specified swatches", () => {
    for (const ps of PRESETS) { const t = deriveTokens({ ...base, preset: ps.id }, ps.native); expect(t["--bg"].toLowerCase()).toBe(ps.canvas.toLowerCase()); expect(t["--surface"].toLowerCase()).toBe(ps.surface.toLowerCase()); expect(t["--text"].toLowerCase()).toBe(ps.text.toLowerCase()); }
  });
});

describe("strict theme JSON validation", () => {
  it("accepts a valid file and rejects malformed ones", () => {
    expect(validatePrefs(base).ok).toBe(true);
    for (const bad of [null, [], { ...base, version: 2 }, { ...base, preset: "x" }, { ...base, accent: "red" }, { ...base, accent: "#12345" }, { ...base, typeScale: 3 }, { ...base, extra: 1 }, { ...base, scheme: "sepia" }, { ...base, "--bg": "url(x)" }])
      expect(validatePrefs(bad).ok).toBe(false);
  });
});
