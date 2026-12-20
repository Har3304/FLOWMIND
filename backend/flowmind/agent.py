"""Adaptive investigation layer.

A planner chooses, step by step, which deterministic tool to run next, based on the objective and on
what earlier steps found. Two planners share one tool registry and one executor:

* RulePlanner: strict offline. Keyword intent plus rules over intermediate results. No model.
* ModelPlanner: asks the configured provider for the next actions as JSON. Every proposed action is
  validated against the registry; anything invalid falls back to the rule planner for that step.

Every number comes from a tool. Model text is typed `model_suggestion` and is rejected if it states a
number the evidence does not contain. Simulations are seeded. No hidden reasoning is stored: each
step records the tool, arguments, the planner's stated reason, a result summary and usage.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import time
from collections import defaultdict
from datetime import datetime

from . import engine, llm, ptree, sim

TOOL_DOC = {
    "profile_data": "Row and case quality: completed, incomplete, quarantined, rejected. No arguments.",
    "discover_process": "Variants, directly-follows graph and a mined process model. No arguments.",
    "rank_bottlenecks": "Transitions ranked by total elapsed wait; flags loops. No arguments.",
    "check_conformance": "Align paths with the reviewed model, or with the mined model if none is reviewed. No arguments.",
    "test_hypothesis": "Test one explanation. args: {kind: loop_wait|slow_step|cohort|period|workload, attribute?: str}",
    "simulate": "Model one approved policy. args: {policy: {kind: reduce_rework_wait, fraction: 0..1} | {kind: cap_rework_wait, cap_hours: n}}",
    "compare_simulations": "Rank the simulated policies. No arguments.",
    "validate_numbers": "Recount with a second implementation and re-run simulations with the same seed. No arguments.",
    "request_evidence": "Record what additional evidence would settle an uncertain conclusion. args: {what: str}",
}
HYP_KINDS = ("loop_wait", "slow_step", "cohort", "period", "workload")


def q(kind, value, unit, source):
    return {"kind": kind, "value": value, "unit": unit, "source": source}


class Investigation:
    def __init__(self, events, end_activities, model_spec, approved_policies, objective, seed=1, stats=None):
        self.events, self.ends, self.spec, self.approved = events, end_activities, model_spec, approved_policies
        self.objective, self.seed, self.stats = objective, seed, stats or {}
        self.analysis = None
        self._unrecognised = classify(objective) == "general"
        self.state = {"objective": objective, "intent": classify(objective), "steps": [], "findings": {}, "hypotheses": [], "simulations": [], "evidence_requests": [],
                      "validation": None, "recommendation": None, "summary": None,
                      "usage": {"model_calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "cost_known": True, "invalid_model_actions": 0, "duration_ms": 0.0}}

    # ---------------------------------------------------------------- tools
    def _a(self):
        if self.analysis is None:
            self.analysis = engine.analyze(self.events, self.ends)
        return self.analysis

    def profile_data(self, **_):
        a = self._a()
        tot = max(1, a["cases"]["total"]["value"])
        excluded = (a["cases"]["incomplete"]["value"] + a["cases"]["quarantined"]["value"]) / tot
        f = {"cases": a["cases"], "excluded_share": q("calculated", excluded, "ratio", "(incomplete + quarantined) / all cases"),
             "rows_rejected": self.stats.get("rows_rejected", 0), "rows_duplicate": self.stats.get("rows_duplicate", 0), "attributes": sorted({k for p in a["per_case"] for k in p["attrs"]})}
        self.state["findings"]["profile"] = f
        return f"{a['cases']['completed']['value']} completed, {a['cases']['incomplete']['value']} incomplete, {a['cases']['quarantined']['value']} quarantined; {excluded:.0%} of cases excluded"

    def discover_process(self, **_):
        a = self._a()
        d = engine.discover_model(self.events, a["end_activities"])
        self.state["findings"]["discovery"] = {"variants": [{"id": v["id"], "activities": v["activities"], "cases": v["cases"], "share": v["share"]} for v in a["variants"][:8]],
                                               "variant_count": len(a["variants"]), "model": {k: d.get(k) for k in ("available", "notation", "operators", "fitness", "precision", "reason")}}
        return f"{len(a['variants'])} variants; model: {d.get('notation') or d.get('reason')}"

    def rank_bottlenecks(self, **_):
        a = self._a()
        tot = sum(e["total_wait_h"]["value"] for e in a["edges"]) or 1.0
        ranked = sorted(a["edges"], key=lambda e: -e["total_wait_h"]["value"])
        f = [{"id": e["id"], "source": e["source"], "target": e["target"], "is_loop": e["is_loop"], "total_wait_h": e["total_wait_h"], "mean_wait_h": e["mean_wait_h"],
              "share_of_wait": q("calculated", e["total_wait_h"]["value"] / tot, "ratio", "edge total wait / all edge waits")} for e in ranked[:6]]
        self.state["findings"]["bottlenecks"] = {"ranked": f, "rework": {k: a["rework"][k] for k in ("activity", "affected_cases", "affected_share", "extra_case_hours")}}
        top = f[0] if f else None
        return f"top wait: {top['source']} → {top['target']} ({top['share_of_wait']['value']:.0%} of elapsed wait{', loop' if top['is_loop'] else ''})" if top else "no transitions"

    def check_conformance(self, **_):
        a = self._a()
        spec, basis = self.spec, "reviewed model"
        if not spec:
            d = engine.discover_model(self.events, a["end_activities"], 0.2)
            if not d.get("available"):
                self.state["findings"]["conformance"] = {"skipped": True, "reason": d.get("reason")}
                return "skipped: no reviewed model and discovery unavailable"
            spec, basis = {"tree": d["tree"], "end_activities": a["end_activities"]}, "mined model (noise 0.2) — not reviewed by a person"
        c = engine.conformance(self.events, spec)
        if c.get("skipped"):
            self.state["findings"]["conformance"] = {"skipped": True, "reason": c["reason"]}
            return "skipped: " + c["reason"]
        self.state["findings"]["conformance"] = {"basis": basis, "case_coverage": c["case_coverage"], "conforming_cases": c["conforming_cases"], "precision": c.get("precision"),
                                                 "deviation_types": [{k: d[k] for k in ("type", "activity", "cases", "explanation")} for d in c["deviation_types"][:6]]}
        return f"{c['conforming_cases']['value']} of {c['completed_cases']['value']} cases fit the {basis}; {len(c['deviation_types'])} deviation types"

    def test_hypothesis(self, kind=None, attribute=None, **_):
        a = self._a()
        pc = a["per_case"]
        aff = [p for p in pc if p["repeats"]]
        una = [p for p in pc if not p["repeats"]]
        mean = lambda xs: statistics.fmean(xs) if xs else 0.0  # noqa: E731
        gap = mean([p["cycle_h"] for p in aff]) - mean([p["cycle_h"] for p in una]) if aff and una else 0.0
        overall = mean([p["cycle_h"] for p in pc])
        hid = f"H-{kind}" + (f"-{attribute}" if attribute else "")
        h = {"id": hid, "kind": kind, "status": "inconclusive", "evidence": [], "metric": None}
        if kind == "loop_wait":
            act = a["rework"]["activity"]
            h["statement"] = f"Repeating '{act}' is what makes affected cases slower." if act else "A rework loop makes some cases slower."
            if not aff or not una:
                h["explanation"] = "No affected or no unaffected cases to compare."
                h["status"] = "refuted" if not aff else "inconclusive"
            else:
                span = mean([p["extra_h"] for p in aff])
                ratio = span / gap if gap > 0 else 0.0
                h["metric"] = q("calculated", ratio, "ratio", "mean loop span / (mean cycle of affected − mean cycle of unaffected)")
                h["status"] = "supported" if 0.6 <= ratio <= 1.4 and len(aff) >= 5 else "refuted" if gap <= 0 or ratio < 0.3 else "inconclusive"
                h["explanation"] = f"Affected cases take {gap:.1f} h longer on average; the loop span averages {span:.1f} h ({ratio:.0%} of the gap); {len(aff)} affected cases."
                h["evidence"] = [{"kind": "rework", "id": act}] + [{"kind": "edge", "id": e["id"]} for e in a["edges"] if e["is_loop"]][:2]
        elif kind == "slow_step":
            fwd = [e for e in a["edges"] if not e["is_loop"]]
            tot = sum(e["total_wait_h"]["value"] for e in fwd) or 1.0
            top = max(fwd, key=lambda e: e["total_wait_h"]["value"], default=None)
            h["statement"] = f"One ordinary step ({top['source']} → {top['target']}) dominates elapsed time for every case." if top else "One ordinary step dominates."
            if top:
                share = top["total_wait_h"]["value"] / tot
                h["metric"] = q("calculated", share, "ratio", "largest forward transition wait / all forward waits")
                h["status"] = "supported" if share >= 0.5 else "refuted" if share < 0.35 else "inconclusive"
                h["explanation"] = f"{top['source']} → {top['target']} carries {share:.0%} of forward elapsed wait (mean {top['mean_wait_h']['value']:.1f} h)."
                h["evidence"] = [{"kind": "edge", "id": top["id"]}]
        elif kind == "cohort":
            attrs = [attribute] if attribute else sorted({k for p in pc for k in p["attrs"]})
            best = (0.0, None, None)
            for at in attrs:
                groups = defaultdict(list)
                for p in una or pc:  # within unaffected cases, so the loop itself is held out
                    groups[p["attrs"].get(at, "")].append(p["cycle_h"])
                ms = {k: mean(v) for k, v in groups.items() if len(v) >= 5}
                if len(ms) >= 2:
                    spread = max(ms.values()) - min(ms.values())
                    if spread > best[0]:
                        best = (spread, at, max(ms, key=ms.get))
            spread, at, worst = best
            h["statement"] = f"A case attribute ({at or 'any logged attribute'}) explains the delay rather than the process."
            if at is None:
                h["explanation"] = "No logged attribute has two groups of at least 5 cases."
                self.state["evidence_requests"].append("Case attributes (customer type, order size, channel) are needed to rule out a cohort effect.")
            else:
                rel = spread / overall if overall else 0.0
                h["metric"] = q("calculated", rel, "ratio", "spread of mean cycle across attribute values (unaffected cases) / overall mean cycle")
                h["status"] = "supported" if rel >= 0.25 else "refuted" if rel < 0.10 else "inconclusive"
                h["explanation"] = f"Among cases without the loop, mean cycle differs by {spread:.1f} h across '{at}' ({rel:.0%} of the overall mean); slowest: {worst}."
                h["evidence"] = [{"kind": "cohorts", "id": at}]
        elif kind == "period":
            xs = sorted(una or pc, key=lambda p: p["start"])
            h["statement"] = "Cases got slower over the period, independent of the loop."
            if len(xs) >= 20:
                first, second = xs[: len(xs) // 2], xs[len(xs) // 2:]
                d = mean([p["cycle_h"] for p in second]) - mean([p["cycle_h"] for p in first])
                rel = d / overall if overall else 0.0
                h["metric"] = q("calculated", rel, "ratio", "(mean cycle second half − first half, unaffected cases) / overall mean cycle")
                h["status"] = "supported" if abs(rel) >= 0.25 else "refuted" if abs(rel) < 0.10 else "inconclusive"
                h["explanation"] = f"Second-half cases differ by {d:+.1f} h on average ({rel:+.0%})."
            else:
                h["explanation"] = "Fewer than 20 cases: too few to compare periods."
        elif kind == "workload":
            h["statement"] = "Waits grow on busy days (a capacity effect)."
            days = defaultdict(list)
            for p in pc:
                days[p["start"][:10]].append(p["cycle_h"] - p["extra_h"])
            pts = [(len(v), mean(v)) for v in days.values()]
            if len(pts) >= 8 and len({x for x, _ in pts}) > 1:
                r = _pearson(pts)
                h["metric"] = q("calculated", r, "correlation", "Pearson r: cases started per day vs mean cycle (loop span removed)")
                h["status"] = "supported" if r >= 0.5 else "refuted" if r < 0.2 else "inconclusive"
                h["explanation"] = f"Correlation between daily starts and cycle time is {r:.2f} over {len(pts)} days."
            else:
                h["explanation"] = "Daily volume does not vary enough to test this."
                self.state["evidence_requests"].append("A longer period with varying daily volume is needed to test a capacity effect.")
        else:
            return f"unknown hypothesis kind '{kind}'"
        self.state["hypotheses"] = [x for x in self.state["hypotheses"] if x["id"] != hid] + [h]
        return f"{hid}: {h['status']} — {h.get('explanation', '')}"

    def simulate(self, policy=None, **_):
        a = self._a()
        if not isinstance(policy, dict) or policy.get("kind") not in self.approved:
            return f"refused: policy is not on the approved list {self.approved}"
        if not a["rework"]["activity"] or not a["rework"]["affected_cases"]["value"]:
            return "refused: no rework loop to change"
        req = sorted(ptree.mandatory(ptree.spec_tree(self.spec))) if self.spec else [a["rework"]["activity"]]
        try:
            s = sim.simulate_policy(a, policy, req, seed=self.seed, n_boot=300)
        except sim.PolicyRefused as e:
            return f"refused: {e}"
        rec = {"policy": policy, "seed": self.seed, "observed_extra_case_hours": s["observed_extra_case_hours"], "modeled_reduction_case_hours": s["modeled_reduction_case_hours"],
               "reduction_interval_95": s["reduction_interval_95"], "mandatory_steps_kept": s["mandatory_steps_kept"], "events_removed": s["events_removed"]}
        self.state["simulations"] = [x for x in self.state["simulations"] if x["policy"] != policy] + [rec]
        return f"modelled reduction {s['modeled_reduction_case_hours']['value']:.1f} case-hours (estimate) for {policy}"

    def compare_simulations(self, **_):
        sims = sorted(self.state["simulations"], key=lambda s: -s["modeled_reduction_case_hours"]["value"])
        self.state["simulations"] = sims
        return "ranked: " + "; ".join(f"{s['policy']} → {s['modeled_reduction_case_hours']['value']:.0f}" for s in sims) if sims else "nothing simulated"

    def validate_numbers(self, **_):
        a = self._a()
        rec = engine.recount_independent(self.events, a["end_activities"])
        checks = [("variant counts match a second implementation", {v["id"]: v["cases"]["value"] for v in a["variants"]} == rec["variants"]),
                  ("transition counts match a second implementation", {e["id"]: e["count"]["value"] for e in a["edges"]} == rec["edges"]),
                  ("variant cases sum to completed cases", sum(v["cases"]["value"] for v in a["variants"]) == a["cases"]["completed"]["value"])]
        req = sorted(ptree.mandatory(ptree.spec_tree(self.spec))) if self.spec else [a["rework"]["activity"]]
        for s in self.state["simulations"]:
            again = sim.simulate_policy(a, s["policy"], req, seed=s["seed"], n_boot=300)
            checks.append((f"simulation {s['policy']} reproduces with the same seed", again["modeled_reduction_case_hours"] == s["modeled_reduction_case_hours"] and again["reduction_interval_95"] == s["reduction_interval_95"]))
            checks.append((f"simulation {s['policy']} left the observation unchanged and removed no events", s["observed_extra_case_hours"] == a["rework"]["extra_case_hours"] and s["events_removed"] == 0))
        self.state["validation"] = [{"check": c, "passed": bool(ok)} for c, ok in checks]
        return f"{sum(1 for _, ok in checks if ok)} of {len(checks)} checks passed"

    def request_evidence(self, what=None, **_):
        w = str(what or "").strip()[:300]
        if w and w not in self.state["evidence_requests"]:
            self.state["evidence_requests"].append(w)
        return "recorded" if w else "nothing recorded"

    # ---------------------------------------------------------------- execution
    def run_tool(self, tool, args, why, by):
        t0 = time.perf_counter()
        if tool not in TOOL_DOC:
            res = f"refused: unknown tool '{tool}'"
        else:
            try:
                res = getattr(self, tool)(**(args if isinstance(args, dict) else {}))
            except Exception as e:  # a tool error is a recorded result, not a crash
                res = f"error: {type(e).__name__}"
        dur = (time.perf_counter() - t0) * 1000
        self.state["steps"].append({"n": len(self.state["steps"]) + 1, "tool": tool, "args": args or {}, "why": str(why)[:300], "chosen_by": by, "result": res, "duration_ms": dur})
        self.state["usage"]["duration_ms"] += dur
        return res

    def note_unrecognised(self, planner_name: str):
        """Offline, an objective that matches no known intent gets the default investigation; say so."""
        if self._unrecognised and planner_name == "rules":
            self.state["objective_note"] = "The offline planner did not recognise this objective and ran its default investigation. It matches keywords only; a model planner is needed to interpret free text."

    def done_tools(self):
        return [(s["tool"], json.dumps(s["args"], sort_keys=True)) for s in self.state["steps"]]

    def finish(self):
        """Deterministic recommendation from the tested hypotheses and simulations."""
        st = self.state
        sup = [h for h in st["hypotheses"] if h["status"] == "supported"]
        alt = [h for h in sup if h["kind"] != "loop_wait"]
        loop = next((h for h in st["hypotheses"] if h["kind"] == "loop_wait"), None)
        sims = st["simulations"]
        failed = [c for c in (st["validation"] or []) if not c["passed"]]
        rec = {"kind": "model_suggestion", "interventions": [], "evidence": [e for h in sup for e in h["evidence"]][:6], "requires_approval": True}
        if failed:
            rec.update(decision="no_recommendation", reason="Validation failed; numbers are not trustworthy until that is resolved.", strength="none")
        elif loop and loop["status"] == "supported" and sims:
            rec.update(decision="trial_change", reason=loop["explanation"], strength="moderate" if alt or st["evidence_requests"] else "strong",
                       interventions=[{"policy": s["policy"], "modeled_reduction_case_hours": s["modeled_reduction_case_hours"], "interval": s["reduction_interval_95"]} for s in sims])
            if alt:
                rec["caution"] = "Another explanation is also supported: " + "; ".join(h["statement"] for h in alt)
        elif alt:
            rec.update(decision="investigate_other_cause", reason=alt[0]["explanation"], strength="moderate")
        elif st["intent"] == "compliance" and st["findings"].get("conformance") and not st["findings"]["conformance"].get("skipped"):
            c = st["findings"]["conformance"]
            rec.update(decision="review_deviations", reason=f"{c['conforming_cases']['value']} cases fit the {c['basis']}; {len(c['deviation_types'])} deviation types need a human finding.", strength="moderate")
        else:
            rec.update(decision="no_intervention_supported", reason="No tested explanation is supported strongly enough to justify a change.", strength="weak")
        st["recommendation"] = rec
        if not st["summary"]:
            st["summary"] = {"kind": "calculated", "text": summarise(st)}


def _pearson(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in pts) / den if den else 0.0


def classify(objective: str) -> str:
    o = objective.lower()
    for intent, words in (("compliance", ("complian", "conform", "skip", "violat", "policy breach", "audit", "follow", "deviat", "mandatory")),
                          ("quality", ("data quality", "missing", "duplicate", "trust the data", "reliable", "clean")),
                          ("whatif", ("what if", "would", "reduce", "halve", "simulate", "cut", "shorten", "remove")),
                          ("delay", ("slow", "delay", "late", "long", "wait", "bottleneck", "loop", "rework", "why", "stuck", "cycle time", "throughput"))):
        if any(w in o for w in words):
            return intent
    return "general"


def summarise(st) -> str:
    parts = [f"Objective: {st['objective']}"]
    for h in st["hypotheses"]:
        parts.append(f"{h['status'].upper()}: {h['statement']} {h.get('explanation', '')}")
    r = st["recommendation"]
    if r:
        parts.append(f"Recommendation ({r['strength']} evidence): {r['decision'].replace('_', ' ')}. {r['reason']}")
        for i in r["interventions"]:
            parts.append(f"Modelled {i['policy']}: {i['modeled_reduction_case_hours']['value']:.0f} case-hours (estimate).")
    if st["evidence_requests"]:
        parts.append("Evidence that would help: " + " ".join(st["evidence_requests"]))
    return " ".join(parts)


class RulePlanner:
    """Offline policy: decides the next step from intent and from what the previous steps found."""

    name = "rules"

    def next(self, inv: Investigation):
        st, done = inv.state, {s["tool"] for s in inv.state["steps"]}
        hyp = {h["kind"]: h for h in st["hypotheses"]}
        intent = st["intent"]
        if "profile_data" not in done:
            return [("profile_data", {}, "Check that the log can be trusted before analysing it.")]
        prof = st["findings"]["profile"]
        if prof["excluded_share"]["value"] > 0.10 and not any("excluded" in e for e in st["evidence_requests"]):
            return [("request_evidence", {"what": f"{prof['excluded_share']['value']:.0%} of cases are excluded (incomplete or ambiguous order). Resolve or complete them before relying on shares."}, "A large excluded share could change every ratio.")]
        if "discover_process" not in done:
            return [("discover_process", {}, "Find the actual paths before judging any of them.")]
        if intent in ("compliance", "general", "quality") and "check_conformance" not in done:
            return [("check_conformance", {}, "The objective is about following the process.")]
        if intent in ("quality", "compliance"):
            return None if "validate_numbers" in done else [("validate_numbers", {}, "Check the counts with a second implementation.")]
        if "rank_bottlenecks" not in done:
            return [("rank_bottlenecks", {}, "Locate where elapsed time accumulates.")]
        b = st["findings"]["bottlenecks"]
        has_loop = bool(b["rework"]["activity"]) and b["rework"]["affected_cases"]["value"] > 0
        if has_loop and "loop_wait" not in hyp:
            return [("test_hypothesis", {"kind": "loop_wait"}, "A rework loop exists; test whether it accounts for the slower cases.")]
        if "slow_step" not in hyp and (not has_loop or hyp.get("loop_wait", {}).get("status") != "supported"):
            return [("test_hypothesis", {"kind": "slow_step"}, "The loop does not explain the delay; test whether one ordinary step dominates.")]
        # competing explanations, chosen from what the data offers
        if "cohort" not in hyp:
            return [("test_hypothesis", {"kind": "cohort"}, "Rule out that a case attribute, not the process, explains the difference.")]
        if "period" not in hyp:
            return [("test_hypothesis", {"kind": "period"}, "Rule out a drift over time.")]
        if hyp.get("slow_step", {}).get("status") in ("supported", "inconclusive") and "workload" not in hyp:
            return [("test_hypothesis", {"kind": "workload"}, "A dominant step may be a capacity effect; test against daily volume.")]
        loop_ok = hyp.get("loop_wait", {}).get("status") == "supported"
        if hyp.get("loop_wait", {}).get("status") == "inconclusive" and not any("loop" in e for e in st["evidence_requests"]):
            return [("request_evidence", {"what": "The loop explanation is inconclusive: more affected cases or the reason each case was sent back would settle it."}, "Do not recommend on an inconclusive test.")]
        if loop_ok and not st["simulations"]:
            extras = sorted(p["extra_h"] for p in inv._a()["per_case"] if p["repeats"])
            cands = [{"kind": "reduce_rework_wait", "fraction": 0.5}, {"kind": "reduce_rework_wait", "fraction": 0.25}, {"kind": "cap_rework_wait", "cap_hours": round(extras[len(extras) // 2] / 2, 1)}]
            return [("simulate", {"policy": c}, "The loop explanation holds; model feasible, approved changes of different strength.") for c in cands if c["kind"] in inv.approved]
        if st["simulations"] and "compare_simulations" not in done:
            return [("compare_simulations", {}, "Rank the modelled changes.")]
        if intent == "delay" and "check_conformance" not in done and loop_ok:
            return [("check_conformance", {}, "Confirm the change would not touch a mandatory step.")]
        if "validate_numbers" not in done:
            return [("validate_numbers", {}, "Check every figure with a second implementation before recommending.")]
        return None


SYSTEM = ("You plan a process-mining investigation. You never compute numbers: you choose tools, and the tools compute. "
          "Reply with one JSON object only: {\"actions\": [{\"tool\": name, \"args\": {}, \"why\": short reason}], \"finish\": false} "
          "with at most 3 actions, or {\"finish\": true, \"summary\": \"<=90 words using only numbers from the state\"}. "
          "Test competing explanations before recommending. Request evidence when a test is inconclusive. Validate numbers before finishing. Tools:\n")


class ModelPlanner:
    name = "model"

    def __init__(self, client: llm.LLMClient, max_calls: int):
        self.client, self.max_calls, self.fallback = client, max_calls, RulePlanner()

    def _compact(self, inv):
        st = inv.state
        f = st["findings"]
        return {"objective": st["objective"], "steps_done": [f"{s['tool']} {json.dumps(s['args'])} -> {s['result'][:140]}" for s in st["steps"]],
                "hypotheses": [{"id": h["id"], "status": h["status"], "explanation": h.get("explanation", "")[:160]} for h in st["hypotheses"]],
                "simulations": [{"policy": s["policy"], "reduction": round(s["modeled_reduction_case_hours"]["value"], 1)} for s in st["simulations"]],
                "attributes": (f.get("profile") or {}).get("attributes", []), "approved_policies": inv.approved, "evidence_requests": st["evidence_requests"],
                "validated": st["validation"] is not None}

    def next(self, inv: Investigation):
        u = inv.state["usage"]
        if u["model_calls"] >= self.max_calls:
            return self._fb(inv, "model-call budget reached")
        try:
            res = self.client.complete(SYSTEM + "\n".join(f"- {k}: {v}" for k, v in TOOL_DOC.items()), json.dumps(self._compact(inv)))
        except llm.ProviderUnavailable as e:
            return self._fb(inv, f"provider unavailable ({e})")
        u["model_calls"] += 1
        u["tokens_in"] += res.tokens_in or 0
        u["tokens_out"] += res.tokens_out or 0
        if res.cost_usd is None:
            u["cost_known"] = False
        else:
            u["cost_usd"] += res.cost_usd
        u["provider"], u["model"], u["source"] = res.provider, res.model, res.source
        obj = _json(res.text)
        if not isinstance(obj, dict):
            u["invalid_model_actions"] += 1
            return self._fb(inv, "model reply was not JSON")
        if obj.get("finish"):
            if inv.state["validation"] is None:  # the model may not skip validation
                return [("validate_numbers", {}, "Required before finishing (enforced by the executor).", "executor")]
            text = str(obj.get("summary", ""))[:900]
            if text and llm.numbers_supported(text, {k: inv.state[k] for k in ("findings", "hypotheses", "simulations")}):
                inv.state["summary"] = {"kind": "model_suggestion", "text": text, "provider": res.provider, "model": res.model, "source": res.source}
            elif text:
                inv.state["summary_rejected"] = "The model's summary stated a number that is not in the evidence; the computed summary is shown instead."
            return None
        out, seen = [], set(inv.done_tools())
        for act in (obj.get("actions") or [])[:3]:
            tool, args = (act or {}).get("tool"), (act or {}).get("args") or {}
            ok = tool in TOOL_DOC and isinstance(args, dict) and (tool != "test_hypothesis" or args.get("kind") in HYP_KINDS)
            if not ok or (tool, json.dumps(args, sort_keys=True)) in seen:
                u["invalid_model_actions"] += 1
                continue
            seen.add((tool, json.dumps(args, sort_keys=True)))
            out.append((tool, args, str((act or {}).get("why", ""))[:300], "model"))
        return out or self._fb(inv, "model proposed nothing valid or new")

    def _fb(self, inv, why):
        nxt = self.fallback.next(inv)
        return None if nxt is None else [(t, a, f"{w} [rule planner: {why}]", "rules") for t, a, w in nxt]


def _json(text: str):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def investigate(inv: Investigation, planner, max_steps: int = 14, on_step=None) -> dict:
    t0 = time.perf_counter()
    inv.note_unrecognised(planner.name)
    while len(inv.state["steps"]) < max_steps:
        nxt = planner.next(inv)
        if not nxt:
            break
        for item in nxt:
            tool, args, why = item[0], item[1], item[2]
            by = item[3] if len(item) > 3 else planner.name
            if len(inv.state["steps"]) >= max_steps:
                break
            inv.run_tool(tool, args, why, by)
            if on_step:
                on_step(inv.state)
    if inv.state["validation"] is None:
        inv.run_tool("validate_numbers", {}, "Always validate before a recommendation.", "executor")
    inv.finish()
    inv.state["usage"]["wall_ms"] = (time.perf_counter() - t0) * 1000
    inv.state["planner"] = planner.name
    inv.state["finished_at"] = datetime.utcnow().isoformat() + "Z"
    return inv.state
