"""Run orchestration: seven logical roles, one shared run ID, checkpointed steps, persisted events.

Roles are deterministic functions with declared inputs, tools, outputs and stop conditions. The only
model call is one optional interpretation in `process_optimisation`, and only in assisted or bounded
mode with a configured provider. No hidden reasoning is stored: traces record decision, tool,
sanitised parameters, result summary, evidence references, duration and cost.
"""
from __future__ import annotations

import threading
import time
import traceback

from sqlalchemy import func, select

from . import engine, llm, service, sim
from .db import session_scope
from .models import DatasetVersion, ProjectionRecord, Run, RunEvent, RunStep, Workspace
from .security import redact, stable_hash

ROLES = [
    {"name": "event_mapping", "title": "Event Mapping Agent", "reads": ["dataset version", "row issues"], "tools": ["ingest.stats"],
     "writes": ["mapping report"], "stop": "no accepted events, or no completed case"},
    {"name": "process_discovery", "title": "Process Discovery Agent", "reads": ["events"], "tools": ["engine.analyze"],
     "writes": ["variants", "directly-follows graph", "rework"], "stop": "none"},
    {"name": "bottleneck_investigation", "title": "Bottleneck Investigation Agent", "reads": ["discovery output"], "tools": ["engine.cohort_check"],
     "writes": ["ranked waits", "cohort mix", "confounder flags"], "stop": "none"},
    {"name": "conformance_review", "title": "Conformance Review Agent", "reads": ["events", "reviewed model"], "tools": ["engine.conformance"],
     "writes": ["alignments", "deviation types"], "stop": "skipped when no reviewed model exists"},
    {"name": "process_optimisation", "title": "Process Optimisation Agent", "reads": ["bottlenecks", "conformance", "approved policy list"],
     "tools": ["proposal rules", "llm.complete (optional, at most once)"], "writes": ["evidence-linked proposals"], "stop": "no rework loop found"},
    {"name": "simulation", "title": "Simulation Agent", "reads": ["discovery output", "requested policy"], "tools": ["sim.simulate_policy", "sim.compare_followup"],
     "writes": ["estimates", "projection record"], "stop": "policy not on the approved list"},
    {"name": "independent_validation", "title": "Independent Validation Agent", "reads": ["all prior outputs", "events"], "tools": ["engine.recount_independent"],
     "writes": ["checks", "label audit"], "stop": "none; failures are reported, not hidden"},
]
STEP_NAMES = [r["name"] for r in ROLES]
_cancel_events: dict[str, threading.Event] = {}


class StopRun(Exception):
    pass


def emit(db, run_id: str, type_: str, payload: dict | None = None):
    seq = (db.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == run_id)) or 0) + 1
    db.add(RunEvent(run_id=run_id, seq=seq, type=type_, payload=payload or {}))
    db.flush()


def create_run(db, ws: Workspace, user, version: DatasetVersion, params: dict, followup: DatasetVersion | None = None, step_mode: bool = False, name: str = "") -> Run:
    m = service.active_model(db, ws.id)
    ih = stable_hash({"v": version.content_hash, "f": followup.content_hash if followup else None, "p": params, "m": m.id if m else None})
    r = Run(workspace_id=ws.id, version_id=version.id, followup_version_id=followup.id if followup else None, name=name[:160],
            params=params, input_hash=ih, step_mode=step_mode, created_by=user.id, status="paused" if step_mode else "queued")
    db.add(r)
    db.flush()
    emit(db, r.id, "run_created", {"steps": STEP_NAMES, "step_mode": step_mode})
    return r


def start_background(run_id: str):
    _cancel_events[run_id] = threading.Event()
    threading.Thread(target=execute, args=(run_id,), daemon=True, name=f"run-{run_id[:8]}").start()


def request_cancel(db, r: Run):
    r.cancel_requested = True
    if r.id in _cancel_events:
        _cancel_events[r.id].set()
    if r.status in ("paused", "queued", "interrupted"):
        r.status = "cancelled"
        emit(db, r.id, "run_cancelled", {})


def mark_interrupted():
    """On startup: a run left 'running' by a stopped process is resumable from its checkpoints."""
    with session_scope() as db:
        for r in db.scalars(select(Run).where(Run.status.in_(("running", "queued")))).all():
            r.status = "interrupted"
            emit(db, r.id, "run_interrupted", {"reason": "server restarted"})


def execute(run_id: str, only_one: bool = False):
    """Run remaining steps. Completed steps are read from checkpoints, never recomputed."""
    try:
        while True:
            with session_scope() as db:
                r = db.get(Run, run_id)
                if r is None or r.status in ("succeeded", "failed", "cancelled"):
                    return
                if r.cancel_requested:
                    r.status = "cancelled"
                    emit(db, run_id, "run_cancelled", {})
                    return
                done = {s.name: s for s in db.scalars(select(RunStep).where(RunStep.run_id == run_id, RunStep.status == "done")).all()}
                todo = [n for n in STEP_NAMES if n not in done]
                if not todo:
                    _finish(db, r, done)
                    return
                name = todo[0]
                r.status = "running"
                emit(db, run_id, "step_started", {"step": name, "index": STEP_NAMES.index(name)})
            with session_scope() as db:
                r = db.get(Run, run_id)
                ws = db.get(Workspace, r.workspace_id)
                prior = {s.name: s.output for s in db.scalars(select(RunStep).where(RunStep.run_id == run_id, RunStep.status == "done")).all()}
                t0 = time.perf_counter()
                out, trace = STEPS[name](db, ws, r, prior)
                dur = (time.perf_counter() - t0) * 1000
                role = ROLES[STEP_NAMES.index(name)]
                trace = {"role": role["title"], "run_id": run_id, "tools_permitted": role["tools"], "stop_condition": role["stop"], "duration_ms": dur, **trace}
                db.merge(RunStep(run_id=run_id, name=name, idx=STEP_NAMES.index(name), status="done", output=out, trace=trace, duration_ms=dur))
                emit(db, run_id, "step_completed", {"step": name, "index": STEP_NAMES.index(name), "duration_ms": dur, "summary": trace.get("result", "")})
                last = name == STEP_NAMES[-1]
                if only_one and not last:
                    r.status = "paused"
                    emit(db, run_id, "run_paused", {"next": STEP_NAMES[STEP_NAMES.index(name) + 1]})
                    return
    except StopRun as e:
        with session_scope() as db:
            r = db.get(Run, run_id)
            r.status, r.error = "failed", redact(str(e))[:500]
            emit(db, run_id, "run_failed", {"error": r.error})
    except Exception as e:  # noqa: BLE001 - recorded, redacted, surfaced to the user as a failed run
        with session_scope() as db:
            r = db.get(Run, run_id)
            if r is not None:
                r.status = "failed"
                r.error = redact(f"{type(e).__name__}: {e}")[:500]
                emit(db, run_id, "run_failed", {"error": r.error, "where": redact(traceback.format_exc(limit=1))[-200:]})
    finally:
        _cancel_events.pop(run_id, None)


def _finish(db, r: Run, done: dict):
    o = {n: done[n].output for n in STEP_NAMES}
    r.result = {
        "run_id": r.id, "input_hash": r.input_hash, "params": r.params,
        "mapping": o["event_mapping"], "analysis": o["process_discovery"], "bottlenecks": o["bottleneck_investigation"],
        "conformance": o["conformance_review"], "proposals": o["process_optimisation"], "simulation": o["simulation"],
        "validation": o["independent_validation"],
        "trace": [done[n].trace for n in STEP_NAMES],
    }
    r.status = "succeeded"
    emit(db, r.id, "run_succeeded", {"checks_failed": sum(1 for c in o["independent_validation"]["checks"] if not c["passed"])})


def _events(db, r: Run, version_id: str | None = None):
    return service.events_for(db, r.workspace_id, version_id or r.version_id)


def _ends(db, r: Run) -> list[str]:
    v = db.get(DatasetVersion, r.version_id)
    return (v.mapping or {}).get("end_activities") or []


# ------------------------------------------------------------ steps
def s_mapping(db, ws, r, prior):
    v = db.get(DatasetVersion, r.version_id)
    st = v.stats
    if not st.get("events_accepted"):
        raise StopRun("no accepted events in this dataset version")
    out = {"version_id": v.id, "version_no": v.version_no, "content_hash": v.content_hash, "stats": st,
           "mapping": {k: v.mapping.get(k) for k in ("case", "activity", "timestamp", "lifecycle", "resource", "default_timezone", "end_activities")},
           "corrections_applied": len(v.corrections)}
    return out, {"decision": "accept the dataset version as mapped; report rejected, duplicate and quarantined rows", "tool": "ingest.stats",
                 "params": {"version": v.version_no}, "result": f"{st['events_accepted']} events, {st['rows_rejected']} rejected, {st['rows_duplicate']} duplicate, {st['cases_quarantined']} cases quarantined",
                 "evidence": [{"kind": "dataset_version", "id": v.id}], "cost_usd": 0.0}


def s_discovery(db, ws, r, prior):
    a = engine.analyze(_events(db, r), _ends(db, r), r.params.get("focus_activity"))
    if a["cases"]["completed"]["value"] == 0:
        raise StopRun("no completed case: check the end activities in the mapping")
    a["discovered_model"] = engine.discover_model(_events(db, r), a["end_activities"], float(r.params.get("noise", 0.0)))
    return a, {"decision": "discover variants and the directly-follows graph over completed cases only", "tool": "engine.analyze",
               "params": {"end_activities": a["end_activities"], "focus_activity": a["focus_activity"]},
               "result": f"{a['cases']['completed']['value']} completed cases, {len(a['variants'])} variants, {len(a['edges'])} edges",
               "evidence": [{"kind": "variant", "id": v["id"]} for v in a["variants"][:5]], "cost_usd": 0.0}


def s_bottleneck(db, ws, r, prior):
    a = prior["process_discovery"]
    ranked = sorted(a["edges"], key=lambda e: -e["total_wait_h"]["value"])
    co = engine.cohort_check(a["per_case"])
    v = db.get(DatasetVersion, r.version_id)
    out = {
        "ranked_edges": [{"id": e["id"], "source": e["source"], "target": e["target"], "total_wait_h": e["total_wait_h"], "is_loop": e["is_loop"]} for e in ranked[:8]],
        "loop_edges": [e["id"] for e in a["edges"] if e["is_loop"]],
        "cohorts": co,
        "missing_event_bias": {"incomplete_cases": a["cases"]["incomplete"], "quarantined_cases": a["cases"]["quarantined"],
                               "rows_rejected": v.stats.get("rows_rejected", 0),
                               "note": "Cases or rows excluded here could change the rework share if they were complete."},
    }
    return out, {"decision": "rank transitions by total elapsed wait; compare affected and unaffected cohorts", "tool": "engine.cohort_check",
                 "params": {"edges": len(a["edges"])}, "result": f"{len(out['loop_edges'])} loop edges; {len(co['confounder_flags'])} cohort imbalances flagged",
                 "evidence": [{"kind": "edge", "id": e["id"]} for e in ranked[:3]], "cost_usd": 0.0}


def s_conformance(db, ws, r, prior):
    m = service.active_model(db, ws.id)
    if not m:
        return {"skipped": True, "reason": "No reviewed model exists for this workspace yet."}, {
            "decision": "skip: there is no reviewed model to compare against", "tool": "none", "params": {}, "result": "skipped", "evidence": [], "cost_usd": 0.0}
    c = engine.conformance(_events(db, r), m.spec)
    c["model_version"] = m.version_no
    c["skipped"] = False
    return c, {"decision": "align each variant with the reviewed model; report log facts, not compliance verdicts", "tool": "engine.conformance",
               "params": {"model_version": m.version_no}, "result": f"{c['conforming_cases']['value']} of {c['completed_cases']['value']} cases conform; {len(c['deviation_types'])} deviation types",
               "evidence": [{"kind": "variant", "id": v["id"]} for v in c["variants"] if not v["conforming"]][:5], "cost_usd": 0.0}


def s_optimise(db, ws, r, prior):
    a = prior["process_discovery"]
    rw = a["rework"]
    proposals = []
    approved = (ws.policy or {}).get("approved_policies", [])
    if rw["activity"] and rw["affected_cases"]["value"]:
        extras = sorted(p["extra_h"] for p in a["per_case"] if p["repeats"])
        med = extras[len(extras) // 2]
        cands = [("P1", {"kind": "reduce_rework_wait", "fraction": 0.5}, f"Halve the wait inside the '{rw['activity']}' loop"),
                 ("P2", {"kind": "cap_rework_wait", "cap_hours": round(med / 2, 1)}, f"Cap the '{rw['activity']}' loop at {round(med / 2, 1)} h")]
        for pid, pol, title in cands:
            if pol["kind"] in approved:
                proposals.append({"id": pid, "kind": "model_suggestion", "title": title, "policy": pol, "keeps_mandatory_steps": True,
                                  "basis": "rule: a loop that adds elapsed time in affected cases is a candidate for a wait-reduction policy",
                                  "evidence": [{"kind": "rework", "id": rw["activity"]}] + [{"kind": "variant", "id": v["id"]} for v in a["variants"] if v["has_rework"]][:3],
                                  "status": "proposed; needs simulation and an approval before any pilot"})
    interp = None
    cost = 0.0
    tool = "proposal rules"
    if proposals and ws.mode in ("assisted", "bounded"):
        facts = {"affected_cases": rw["affected_cases"]["value"], "affected_share": rw["affected_share"]["value"], "extra_case_hours": rw["extra_case_hours"]["value"],
                 "activity": rw["activity"], "confounders": [f["attribute"] + "=" + f["value"] for f in prior["bottleneck_investigation"]["cohorts"]["confounder_flags"]]}
        try:
            res = llm.get_client().complete(
                "You explain process-mining findings to an operations lead in at most 80 words. Use only the numbers given. Do not mention cost, savings or people.",
                "Facts: " + str(facts) + " Explain why this loop is worth testing and what could mislead.", _cancel_events.get(r.id))
            ok = llm.numbers_supported(res.text, facts)
            interp = {"kind": "model_suggestion", "text": res.text if ok else None, "rejected": None if ok else "the model stated a number that is not in the evidence",
                      "provider": res.provider, "model": res.model, "source": res.source, "tokens_in": res.tokens_in, "tokens_out": res.tokens_out, "latency_ms": res.latency_ms, "cost_usd": res.cost_usd}
            cost = res.cost_usd
            tool = f"proposal rules + llm.complete ({res.source})"
        except llm.ProviderUnavailable as e:
            interp = {"kind": "unavailable", "text": None, "reason": str(e)}
    out = {"proposals": proposals, "interpretation": interp, "model_calls": 1 if interp and interp.get("kind") == "model_suggestion" else 0}
    return out, {"decision": "propose only policies on the approved list that keep mandatory steps", "tool": tool, "params": {"approved_policies": approved},
                 "result": f"{len(proposals)} proposals", "evidence": [e for p in proposals for e in p["evidence"]][:4], "cost_usd": cost}


def s_simulation(db, ws, r, prior):
    a = prior["process_discovery"]
    pol = r.params.get("policy")
    if not pol or not a["rework"]["activity"]:
        return {"skipped": True, "reason": "No policy requested or no rework loop found."}, {"decision": "skip", "tool": "none", "params": {}, "result": "skipped", "evidence": [], "cost_usd": 0.0}
    if pol.get("kind") not in (ws.policy or {}).get("approved_policies", []) and pol.get("kind") != "skip_activity":
        raise StopRun(f"policy '{pol.get('kind')}' is not on this workspace's approved list")
    m = service.active_model(db, ws.id)
    from . import ptree
    required = sorted(ptree.mandatory(ptree.spec_tree(m.spec))) if m else [a["rework"]["activity"]]
    try:
        s = sim.simulate_policy(a, pol, required, seed=int(r.params.get("seed", 1)), n_boot=int(r.params.get("replications", 500)))
    except sim.PolicyRefused as e:
        raise StopRun(str(e)) from e
    s["skipped"] = False
    s["histogram"] = _hist([c["observed_cycle_h"] for c in s["cases"]], [c["modeled_cycle_h"] for c in s["cases"]])
    # separate queue view (stochastic, paired replications); inputs taken from the logged events
    focus = a["rework"]["activity"]
    loop = next((e for e in a["edges"] if e["is_loop"] and e["source"] == focus), None)
    into = [e for e in a["edges"] if e["target"] == focus and not e["is_loop"]]
    t0 = min((p["start"] for p in a["per_case"]), default=None)
    if loop and into and t0:
        from datetime import datetime
        base_t = datetime.fromisoformat(t0)
        arr = sorted((datetime.fromisoformat(p["start"]) - base_t).total_seconds() / 3600 for p in a["per_case"])
        frac = pol.get("fraction", 0.5) if pol.get("kind") == "reduce_rework_wait" else 0.5
        s["queue_view"] = sim.queue_sim(arr, [max(0.05, into[0]["mean_wait_h"]["value"])], a["rework"]["affected_share"]["value"], [loop["mean_wait_h"]["value"]],
                                        int(r.params.get("servers", 2)), 1.0 - frac, seed=int(r.params.get("seed", 1)), replications=40)
    else:
        s["queue_view"] = {"skipped": True, "reason": "no loop edge to model"}
    s["followup"] = None
    if r.followup_version_id:
        fv = db.get(DatasetVersion, r.followup_version_id)
        fa = engine.analyze(_events(db, r, fv.id), (fv.mapping or {}).get("end_activities") or [], a["rework"]["activity"])
        cmp_ = sim.compare_followup(s, fa)
        base_share, fu_share = a["rework"]["affected_share"]["value"], fa["rework"]["affected_share"]["value"]
        conf = [f"{f['attribute']}={f['value']} differs between cohorts by {f['difference']:+.0%}" for f in prior["bottleneck_investigation"]["cohorts"]["confounder_flags"]]
        if abs(base_share - fu_share) > 0.02:
            conf.append(f"rework share changed from {base_share:.0%} to {fu_share:.0%} between periods")
        conf.append("no control group: the periods may differ for reasons unrelated to the change")
        rec = ProjectionRecord(workspace_id=ws.id, run_id=r.id, baseline_version_id=r.version_id, followup_version_id=fv.id, policy=pol, comparison=cmp_, confounders=conf)
        db.add(rec)
        db.flush()
        s["followup"] = {"record_id": rec.id, "comparison": cmp_, "confounders": conf, "completed_cases": fa["cases"]["completed"],
                         "histogram": _hist([c["observed_cycle_h"] for c in s["cases"]], [p["cycle_h"] for p in fa["per_case"]])}
    return s, {"decision": "apply the requested policy to affected cases only; keep every event", "tool": "sim.simulate_policy", "params": {"policy": pol, "seed": s["seed"]},
               "result": f"modelled reduction {s['modeled_reduction_case_hours']['value']:.1f} case-hours (estimate)", "evidence": [{"kind": "rework", "id": a["rework"]["activity"]}], "cost_usd": 0.0}


def _hist(a: list[float], b: list[float], bins: int = 12) -> dict:
    """Shared bins so observed and comparison distributions sit on matched axes."""
    both = a + b
    if not both:
        return {"edges": [], "a": [], "b": []}
    lo, hi = min(both), max(both)
    if hi <= lo:
        hi = lo + 1.0
    w = (hi - lo) / bins
    edges = [lo + i * w for i in range(bins + 1)]

    def count(xs):
        c = [0] * bins
        for x in xs:
            c[min(bins - 1, int((x - lo) / w))] += 1
        return c

    return {"edges": edges, "a": count(a), "b": count(b), "unit": "hours", "n_a": len(a), "n_b": len(b)}


def s_validation(db, ws, r, prior):
    a = prior["process_discovery"]
    rec = engine.recount_independent(_events(db, r), a["end_activities"])
    n = a["cases"]["completed"]["value"]
    checks = [
        ("variant case counts sum to completed cases", sum(v["cases"]["value"] for v in a["variants"]) == n),
        ("variant counts match independent recount", {v["id"]: v["cases"]["value"] for v in a["variants"]} == rec["variants"]),
        ("graph edges match independent trace recount", {e["id"]: e["count"]["value"] for e in a["edges"]} == rec["edges"]),
        ("incomplete and quarantined cases are outside completed-cycle metrics", len(a["per_case"]) == n),
    ]
    s = prior["simulation"]
    if not s.get("skipped"):
        checks += [
            ("simulation left the observed figure unchanged", s["observed_extra_case_hours"] == a["rework"]["extra_case_hours"]),
            ("simulation removed no events", s["events_removed"] == 0),
            ("mandatory steps kept in simulation", all(s["mandatory_steps_kept"].values())),
            ("every simulated figure is labelled estimated", all(s[k]["kind"] == "estimated" for k in ("modeled_extra_case_hours", "modeled_reduction_case_hours", "reduction_interval_95"))),
        ]
    c = prior["conformance_review"]
    if not c.get("skipped"):
        checks.append(("conforming + deviating cases equal completed cases", sum(v["cases"] for v in c["variants"]) == n))
        if c.get("cross_check", {}).get("costs_agree") is not None:
            checks.append(("alignment costs agree with r4pm", c["cross_check"]["costs_agree"]))
    kinds: dict[str, int] = {}

    def walk(o):
        if isinstance(o, dict):
            if set(o) >= {"kind", "value", "unit", "source"}:
                kinds[o["kind"]] = kinds.get(o["kind"], 0) + 1
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk({k: v for k, v in prior.items()})
    checks.append(("every labelled figure is observed, calculated or estimated", set(kinds) <= {"observed", "calculated", "estimated"}))
    out = {"checks": [{"check": n_, "passed": bool(ok)} for n_, ok in checks], "label_counts": kinds,
           "separation": {"observed_and_calculated": "counts and arithmetic on logged events", "estimated": "simulation output only", "model_suggestion": "proposals and any model text",
                          "human_decision": "review history entries"}}
    failed = [c_ for c_ in out["checks"] if not c_["passed"]]
    return out, {"decision": "recount with a second implementation; audit labels; report failures", "tool": "engine.recount_independent", "params": {},
                 "result": f"{len(out['checks']) - len(failed)} of {len(out['checks'])} checks passed", "evidence": [], "cost_usd": 0.0}


STEPS = {"event_mapping": s_mapping, "process_discovery": s_discovery, "bottleneck_investigation": s_bottleneck, "conformance_review": s_conformance,
         "process_optimisation": s_optimise, "simulation": s_simulation, "independent_validation": s_validation}
