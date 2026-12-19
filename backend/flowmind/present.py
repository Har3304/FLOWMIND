"""Presenter view, exports and the Ask panel. Redaction happens here, at the API boundary."""
from __future__ import annotations

import csv
import html
import io

from .security import csv_safe

_DROP = {"attrs", "start", "last_seen", "row_no", "resource", "event_id", "ts", "tz", "example_cases", "examples", "content_hash", "mapping", "trace"}


def presenter(result: dict) -> dict:
    """Case aliases become ordinal labels; timestamps, resources, row numbers and source details are removed."""
    names: dict[str, str] = alias_map(result)

    def alias(v: str) -> str:
        if v not in names:
            names[v] = f"Case {len(names) + 1}"
        return names[v]

    def walk(o):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if k in _DROP:
                    continue
                if k == "case" and isinstance(v, str):
                    out[k] = alias(v)
                elif k == "confounders" or k == "mix" or k == "confounder_flags":
                    out[k] = v
                else:
                    out[k] = walk(v)
            return out
        if isinstance(o, list):
            return [walk(x) for x in o]
        return o

    r = walk(result)
    r["presenter_view"] = True
    return r


def alias_map(result: dict) -> dict[str, str]:
    """Stable ordinal labels: completed cases in result order first, so a label can be resolved again."""
    steps = result.get("steps_done") or {}
    a = result.get("analysis") or steps.get("process_discovery") or {}
    return {p["case"]: f"Case {i + 1}" for i, p in enumerate(a.get("per_case", []))}


def edges_csv(result: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["source", "target", "transitions (observed)", "cases (observed)", "mean wait h (calculated)", "median wait h (calculated)", "total wait case-hours (calculated)", "loop transitions (observed)"])
    for e in result["analysis"]["edges"]:
        w.writerow([csv_safe(e["source"]), csv_safe(e["target"]), e["count"]["value"], e["cases"]["value"], f"{e['mean_wait_h']['value']:.4f}",
                    f"{e['median_wait_h']['value']:.4f}", f"{e['total_wait_h']['value']:.4f}", e["loop_count"]["value"]])
    return buf.getvalue()


def _n(x, nd=1):
    return f"{x:,.{nd}f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"


def brief_html(result: dict, run_name: str, ws_name: str, created: str) -> str:
    """Self-contained decision brief a buyer can take into a meeting. All text is escaped."""
    e = html.escape
    a, s, b, c, v = result["analysis"], result["simulation"], result["bottlenecks"], result["conformance"], result["validation"]
    rw = a["rework"]
    rows = "".join(f"<tr><td>{e(SEPJ(x['activities']))}</td><td class=n>{x['cases']['value']}</td><td class=n>{x['share']['value']:.0%}</td><td class=n>{_n(x['extra_case_hours']['value'])}</td></tr>" for x in a["variants"])
    simhtml = "<p>No policy was simulated in this run.</p>"
    if not s.get("skipped"):
        lo, hi = s["reduction_interval_95"]["value"]
        simhtml = (f"<p class=big><span class=tag est>ESTIMATED</span> {_n(s['modeled_reduction_case_hours']['value'])} case-hours modelled reduction "
                   f"<small>(95% case-bootstrap interval {_n(lo, 0)}–{_n(hi, 0)}; seed {s['seed']}, {s['bootstrap_replications']} replications)</small></p>"
                   f"<p>Assumption: <code>{e(str(s['policy']))}</code>. Mandatory steps kept: {e(', '.join(s['mandatory_steps_kept']))}. Events removed: {s['events_removed']}.</p>"
                   "<ul>" + "".join(f"<li>{e(x)}</li>" for x in s["assumptions"]) + "</ul>"
                   f"<p><b>Not claimed:</b> {e(', '.join(s['not_claimed']))}.</p>")
        if s.get("followup"):
            f = s["followup"]["comparison"]
            simhtml += (f"<h2>Projection versus later observation</h2><p>Projected {_n(f['projected_extra_h_per_affected_case']['value'])} h per affected case "
                        f"<span class=tag est>ESTIMATED</span>; later observed {_n(f['observed_extra_h_per_affected_case']['value'])} h <span class=tag>CALCULATED</span>; "
                        f"error {_n(f['error_h']['value'])} h ({f['abs_pct_error']['value']:.0%}).</p><ul>" + "".join(f"<li>{e(x)}</li>" for x in s["followup"]["confounders"]) + "</ul>")
    conf = "".join(f"<li>{e(x['attribute'])} = {e(x['value'])}: {x['difference']:+.0%} between affected and unaffected cases</li>" for x in b["cohorts"]["confounder_flags"]) or "<li>No attribute imbalance above 10 points in the logged attributes.</li>"
    confm = "<p>No reviewed model; conformance not assessed.</p>" if c.get("skipped") else (
        f"<p>{c['conforming_cases']['value']} of {c['completed_cases']['value']} completed cases follow the reviewed model (v{c['model_version']}).</p><ul>"
        + "".join(f"<li>{e(d['type'].replace('_', ' '))} — {e(d['activity'])}: {d['cases']} cases. {e(d['explanation'])}</li>" for d in c["deviation_types"]) + "</ul>")
    checks = "".join(f"<li>{'PASS' if x['passed'] else 'FAIL'} — {e(x['check'])}</li>" for x in v["checks"])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>FLOWMIND decision brief</title>
<style>body{{font:15px/1.5 Georgia,serif;max-width:820px;margin:32px auto;padding:0 20px;color:#16392e}}h1{{font-size:26px;margin:0}}h2{{font-size:17px;margin:26px 0 6px;border-top:1px solid #9bb;padding-top:12px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #cdd;padding:6px 8px;text-align:left;font:13px system-ui}}.n{{text-align:right;font-variant-numeric:tabular-nums}}
.big{{font-size:20px}}.tag{{font:600 11px system-ui;border:1px solid;padding:1px 6px;border-radius:3px;letter-spacing:.04em}}small{{font-size:13px}}code{{font-size:12px}}</style>
<h1>Decision brief: {e(run_name or 'analysis run')}</h1><p><small>{e(ws_name)} · {e(created)} · run {e(result['run_id'][:8])} · input {e(result['input_hash'][:12])}</small></p>
<h2>The decision</h2><p>Is the repeat-{e(str(rw['activity']))} loop worth a trial change?</p>
<p class=big><span class=tag>OBSERVED</span> {rw['affected_cases']['value']} of {a['cases']['completed']['value']} completed cases ({rw['affected_share']['value']:.0%}) repeat {e(str(rw['activity']))};
{rw['activity_events']['value']} {e(str(rw['activity']))} events. <span class=tag>CALCULATED</span> {_n(rw['extra_case_hours']['value'])} extra case-hours.</p>
<p><small>Case-hours are elapsed time between logged events. They are not labour hours and not a saving. {a['cases']['incomplete']['value']} incomplete and {a['cases']['quarantined']['value']} quarantined cases are outside these figures.</small></p>
<h2>Modelled change</h2>{simhtml}
<h2>What could mislead</h2><ul>{conf}<li>{e(b['cohorts']['caveat'])}</li><li>{e(b['missing_event_bias']['note'])}</li></ul>
<h2>Variants</h2><table><tr><th>Path</th><th class=n>Cases</th><th class=n>Share</th><th class=n>Extra case-hours</th></tr>{rows}</table>
<h2>Conformance</h2>{confm}<h2>Validation</h2><ul>{checks}</ul></html>"""


def SEPJ(xs):
    return " → ".join(xs)


# ------------------------------------------------------------ Ask panel
SUGGESTIONS = {
    "run": [("why_costly", "Why does this loop matter?"), ("what_uncertain", "What could make this estimate wrong?"), ("save_scenario", "Save this assumption as a scenario")],
    "variant": [("variant_facts", "How common and how slow is this path?"), ("why_deviates", "Why is this path a deviation?"), ("record_finding", "Record a review finding for this path")],
    "edge": [("edge_facts", "How long do cases wait on this transition?"), ("why_costly", "Is this transition part of the loop?")],
    "case": [("case_facts", "Where did this case wait?")],
}


def answer(result: dict, record: dict, intent: str) -> dict:
    """Deterministic, evidence-linked answers. Returns text, evidence refs and an optional change proposal."""
    a, s, b, c = result["analysis"], result["simulation"], result["bottlenecks"], result["conformance"]
    rw = a["rework"]
    rid = result["run_id"]
    ev = lambda kind, id_: {"kind": kind, "id": id_, "run_id": rid}  # noqa: E731
    if intent == "why_costly":
        loops = [e for e in a["edges"] if e["is_loop"]]
        t = (f"{rw['affected_cases']['value']} of {a['cases']['completed']['value']} completed cases repeat '{rw['activity']}' (observed). "
             f"Between the first and last '{rw['activity']}' those cases accumulate {rw['extra_case_hours']['value']:.0f} case-hours (calculated, elapsed time). "
             + (f"The return transition is {loops[0]['source']} → {loops[0]['target']}, taken {loops[0]['loop_count']['value']} times." if loops else ""))
        return {"text": t, "kind": "calculated", "evidence": [ev("rework", rw["activity"])] + [ev("edge", e["id"]) for e in loops[:2]], "proposal": None}
    if intent == "what_uncertain":
        fl = b["cohorts"]["confounder_flags"]
        t = "The estimate assumes only the loop wait changes. " + (f"{len(fl)} logged attribute(s) differ between affected and unaffected cases, e.g. {fl[0]['attribute']} = {fl[0]['value']} ({fl[0]['difference']:+.0%}). " if fl else "No logged attribute differs by more than 10 points. ")
        t += f"{a['cases']['incomplete']['value']} incomplete and {a['cases']['quarantined']['value']} quarantined cases are not in the figures. "
        if not s.get("skipped"):
            lo, hi = s["reduction_interval_95"]["value"]
            t += f"The bootstrap interval {lo:.0f}–{hi:.0f} case-hours covers case sampling only."
        return {"text": t, "kind": "calculated", "evidence": [ev("cohorts", "mix"), ev("validation", "checks")], "proposal": None}
    if intent == "save_scenario":
        if s.get("skipped"):
            return {"text": "This run has no simulated policy to save.", "kind": "calculated", "evidence": [], "proposal": None}
        return {"text": "I can propose saving this assumption as a named scenario. Nothing changes until it is approved or allowed by workspace policy.", "kind": "model_suggestion", "evidence": [ev("simulation", "policy")],
                "proposal": {"kind": "save_scenario", "payload": {"name": f"{rw['activity']} loop wait", "policy": s["policy"]}}}
    if record.get("type") == "variant":
        v = next((x for x in a["variants"] if x["id"] == record.get("id")), None)
        if not v:
            return {"text": "That path is not in this run.", "kind": "calculated", "evidence": [], "proposal": None}
        if intent == "variant_facts":
            return {"text": f"{v['cases']['value']} cases ({v['share']['value']:.0%}) follow this path (observed). Median cycle {v['median_cycle_h']['value']:.1f} h; {v['extra_case_hours']['value']:.0f} extra case-hours in total (calculated).",
                    "kind": "calculated", "evidence": [ev("variant", v["id"])], "proposal": None}
        cv = None if c.get("skipped") else next((x for x in c["variants"] if x["id"] == v["id"]), None)
        if intent == "why_deviates":
            if cv is None:
                return {"text": "There is no reviewed model to compare against.", "kind": "calculated", "evidence": [], "proposal": None}
            t = "This path follows the reviewed model." if cv["conforming"] else " ".join(d["explanation"] for d in cv["deviations"])
            return {"text": t, "kind": "calculated", "evidence": [ev("variant", v["id"]), ev("model", str(c["model_version"]))], "proposal": None}
        if intent == "record_finding":
            return {"text": "I can propose recording a finding for this path. A reviewer decides whether it is a logging gap, an accepted exception or verified noncompliance.", "kind": "model_suggestion", "evidence": [ev("variant", v["id"])],
                    "proposal": {"kind": "record_finding", "payload": {"ref": v["id"], "finding": "logging_gap", "note": "Proposed from Ask panel; reviewer to confirm or change."}}}
    if record.get("type") == "edge":
        e_ = next((x for x in a["edges"] if x["id"] == record.get("id")), None)
        if e_:
            return {"text": f"{e_['source']} → {e_['target']}: {e_['count']['value']} transitions in {e_['cases']['value']} cases (observed). Mean wait {e_['mean_wait_h']['value']:.1f} h, median {e_['median_wait_h']['value']:.1f} h (calculated)."
                    + (" It returns to an earlier step, so it is part of a loop." if e_["is_loop"] else ""), "kind": "calculated", "evidence": [ev("edge", e_["id"])], "proposal": None}
    if record.get("type") == "case":
        p = next((x for x in a["per_case"] if x["case"] == record.get("id")), None)
        if p:
            return {"text": f"Cycle time {p['cycle_h']:.1f} h; {p['repeats']} repeat(s) of '{rw['activity']}' adding {p['extra_h']:.1f} h (calculated from logged timestamps).", "kind": "calculated", "evidence": [ev("case", p["case"])], "proposal": None}
    return {"text": "I can't answer that from this run's evidence.", "kind": "calculated", "evidence": [], "proposal": None}
