"""Process mining calculations. Discovery is an in-house trace scan; conformance is an optimal alignment (see conformance()).

Every number returned is tagged with its epistemic kind (see schemas.Q): `observed` values are counts
of logged events, `calculated` values are derived from them by a stated formula. Nothing in this
module estimates or simulates.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from .ingest import Ev

SEP = " → "


def q(kind: str, value, unit: str, source: str) -> dict:
    return {"kind": kind, "value": value, "unit": unit, "source": source}


@dataclass
class Case:
    alias: str
    events: list[Ev]  # completion events in validated order
    status: str  # completed | incomplete | quarantined
    attrs: dict

    @property
    def trace(self) -> tuple[str, ...]:
        return tuple(e.activity for e in self.events)

    @property
    def cycle_hours(self) -> float:
        return hours(self.events[0].ts, self.events[-1].ts)


def hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600.0


def infer_end_activities(events: list[Ev]) -> list[str]:
    last: dict[str, Ev] = {}
    for e in events:
        if e.lifecycle == "complete" and not e.quarantined:
            if e.case_alias not in last or (e.ts, e.seq) > (last[e.case_alias].ts, last[e.case_alias].seq):
                last[e.case_alias] = e
    c = Counter(e.activity for e in last.values())
    return [c.most_common(1)[0][0]] if c else []


def build_cases(events: list[Ev], end_activities: list[str]) -> list[Case]:
    by: dict[str, list[Ev]] = defaultdict(list)
    for e in events:
        by[e.case_alias].append(e)
    cases = []
    ends = set(end_activities)
    for alias, evs in by.items():
        evs.sort(key=lambda e: e.seq)
        comp = [e for e in evs if e.lifecycle == "complete"] or evs
        if any(e.quarantined for e in evs):
            st = "quarantined"
        elif comp[-1].activity in ends:
            st = "completed"
        else:
            st = "incomplete"
        cases.append(Case(alias, comp, st, dict(comp[0].attrs)))
    cases.sort(key=lambda c: (c.events[0].ts, c.alias))
    return cases


def variant_id(trace: tuple[str, ...]) -> str:
    import hashlib

    return "V-" + hashlib.sha256("\x1f".join(trace).encode()).hexdigest()[:8]


def analyze(events: list[Ev], end_activities: list[str], focus_activity: str | None = None) -> dict:
    """Variants, directly-follows graph, waiting times and rework over completed cases.

    Rework definition (calculated): a case has rework on activity A when A completes more than once.
    Extra case-hours for that case = time from the first to the last completion of A, i.e. the span
    of the loop. It is elapsed case time, not labour time and not a cost.
    """
    miner = "flowmind trace scan"
    assumed_end = False
    if not end_activities:
        end_activities = infer_end_activities(events)
        assumed_end = True
    cases = build_cases(events, end_activities)
    done = [c for c in cases if c.status == "completed"]
    open_ = [c for c in cases if c.status == "incomplete"]
    quar = [c for c in cases if c.status == "quarantined"]
    n = len(done)

    # --- directly-follows graph and variants on completed cases
    dfg, starts, ends_ = ({}, {}, {})
    variants_pm = {}
    for c in done:
        t = c.trace
        variants_pm[t] = variants_pm.get(t, 0) + 1
        starts[t[0]] = starts.get(t[0], 0) + 1
        ends_[t[-1]] = ends_.get(t[-1], 0) + 1
        for x, y in zip(t, t[1:], strict=False):
            dfg[(x, y)] = dfg.get((x, y), 0) + 1

    # --- waits per edge and back-edge detection, computed from traces
    edge_waits: dict[tuple[str, str], list[float]] = defaultdict(list)
    edge_cases: dict[tuple[str, str], set[str]] = defaultdict(set)
    back_edges: Counter = Counter()
    for c in done:
        seen = set()
        for a, b in zip(c.events, c.events[1:], strict=False):
            seen.add(a.activity)
            k = (a.activity, b.activity)
            edge_waits[k].append(hours(a.ts, b.ts))
            edge_cases[k].add(c.alias)
            if b.activity in seen:
                back_edges[k] += 1

    act_counts = Counter(e.activity for c in done for e in c.events)
    order: dict[str, list[float]] = defaultdict(list)
    for c in done:
        firsts: dict[str, int] = {}
        for i, e in enumerate(c.events):
            firsts.setdefault(e.activity, i)
        for a, i in firsts.items():
            order[a].append(i)
    rank = {a_: statistics.fmean(v) for a_, v in order.items()}
    edges = []
    for (a, b), cnt in sorted(dfg.items(), key=lambda kv: (-kv[1], kv[0])):
        w = edge_waits[(a, b)]
        edges.append({
            "id": f"{a}\x1f{b}", "source": a, "target": b,
            "count": q("observed", int(cnt), "transitions", f"{miner} directly-follows count"),
            "cases": q("observed", len(edge_cases[(a, b)]), "cases", "trace scan"),
            "mean_wait_h": q("calculated", statistics.fmean(w) if w else 0.0, "hours", "mean(completion[b]-completion[a])"),
            "median_wait_h": q("calculated", statistics.median(w) if w else 0.0, "hours", "median(completion[b]-completion[a])"),
            "total_wait_h": q("calculated", sum(w), "case-hours", "sum(completion[b]-completion[a])"),
            "is_loop": rank[b] <= rank[a],
            "loop_count": q("observed", int(cnt) if rank[b] <= rank[a] else 0, "transitions", "transitions that return to an earlier or the same step"),
        })
    nodes = [
        {"id": a, "count": q("observed", int(k), "events", "event count"), "rank": statistics.fmean(order[a]),
         "is_start": a in starts, "is_end": a in ends_}
        for a, k in sorted(act_counts.items(), key=lambda kv: (statistics.fmean(order[kv[0]]), kv[0]))
    ]

    # --- rework
    repeated = Counter()
    for c in done:
        cc = Counter(c.trace)
        for a, k in cc.items():
            if k > 1:
                repeated[a] += 1
    # Default focus: the repeated activity latest in the flow, i.e. the step whose repeat closes the loop.
    # The span first->last completion of that step is the whole loop. Users can pick another activity.
    focus = focus_activity or (max(repeated, key=lambda a: (statistics.fmean(order[a]), repeated[a], a)) if repeated else None)
    per_case = []
    extra_by_variant: dict[str, float] = defaultdict(float)
    for c in done:
        ext, reps = 0.0, 0
        if focus:
            ts = [e.ts for e in c.events if e.activity == focus]
            reps = max(0, len(ts) - 1)
            if reps:
                ext = hours(ts[0], ts[-1])
        vid = variant_id(c.trace)
        extra_by_variant[vid] += ext
        per_case.append({"case": c.alias, "variant": vid, "cycle_h": c.cycle_hours, "extra_h": ext, "repeats": reps,
                         "start": c.events[0].ts.isoformat(), "attrs": c.attrs})
    affected = [p for p in per_case if p["repeats"] > 0]
    total_extra = sum(p["extra_h"] for p in affected)
    focus_events = act_counts.get(focus, 0) if focus else 0

    variants = []
    for trace, cnt in sorted(variants_pm.items(), key=lambda kv: (-(kv[1] if isinstance(kv[1], int) else len(kv[1])), kv[0])):
        k = cnt if isinstance(cnt, int) else len(cnt)
        vid = variant_id(tuple(trace))
        cyc = [p["cycle_h"] for p in per_case if p["variant"] == vid]
        variants.append({
            "id": vid, "activities": list(trace),
            "cases": q("observed", int(k), "cases", f"{miner} variant count"),
            "share": q("calculated", k / n if n else 0.0, "ratio", "cases / completed cases"),
            "extra_case_hours": q("calculated", extra_by_variant[vid], "case-hours", f"sum(last-first completion of '{focus}')"),
            "median_cycle_h": q("calculated", statistics.median(cyc) if cyc else 0.0, "hours", "median(case end - case start)"),
            "has_rework": bool(focus and Counter(trace)[focus] > 1),
        })

    return {
        "miner": miner,
        "end_activities": end_activities,
        "end_activities_assumed": assumed_end,
        "focus_activity": focus,
        "cases": {
            "completed": q("observed", n, "cases", "last completion event is an end activity"),
            "incomplete": q("observed", len(open_), "cases", "no end activity logged"),
            "quarantined": q("observed", len(quar), "cases", "ambiguous event order, awaiting review"),
            "total": q("observed", len(cases), "cases", "distinct case identifiers"),
        },
        "incomplete_cases": [{"case": c.alias, "last_activity": c.events[-1].activity, "events": len(c.events),
                              "last_seen": c.events[-1].ts.isoformat()} for c in open_][:200],
        "quarantined_cases": [{"case": c.alias, "events": len(c.events)} for c in quar][:200],
        "variants": variants,
        "nodes": nodes,
        "edges": edges,
        "start_activities": {k: int(v) for k, v in starts.items()},
        "end_activity_counts": {k: int(v) for k, v in ends_.items()},
        "rework": {
            "activity": focus,
            "affected_cases": q("observed", len(affected), "cases", f"cases with more than one '{focus}' completion"),
            "affected_share": q("calculated", len(affected) / n if n else 0.0, "ratio", "affected cases / completed cases"),
            "activity_events": q("observed", int(focus_events), "events", f"'{focus}' completion events in completed cases"),
            "extra_case_hours": q("calculated", total_extra, "case-hours", f"sum over affected cases of (last - first '{focus}' completion)"),
            "repeated_activities": {a: int(k) for a, k in repeated.items()},
        },
        "per_case": per_case,
    }


def recount_independent(events: list[Ev], end_activities: list[str]) -> dict:
    """Second implementation used by the validator: Counter-based, shares only case assembly."""
    cases = [c for c in build_cases(events, end_activities) if c.status == "completed"]
    var = Counter(c.trace for c in cases)
    edge = Counter()
    for c in cases:
        t = c.trace
        for i in range(len(t) - 1):
            edge[(t[i], t[i + 1])] += 1
    return {"completed": len(cases), "variants": {variant_id(k): v for k, v in var.items()},
            "edges": {f"{a}\x1f{b}": v for (a, b), v in edge.items()}}


def case_trace(events: list[Ev], alias: str) -> list[dict]:
    evs = sorted((e for e in events if e.case_alias == alias), key=lambda e: e.seq)
    out = []
    prev = None
    for e in evs:
        out.append({"seq": e.seq, "event_id": e.event_id, "activity": e.activity, "lifecycle": e.lifecycle,
                    "ts": e.ts.isoformat(), "tz": e.tz, "resource": e.resource_alias, "row_no": e.row_no,
                    "wait_h": hours(prev.ts, e.ts) if prev else None})
        prev = e
    return out


# ---------------------------------------------------------------- conformance
def validate_model_spec(spec: dict) -> list[str]:
    from . import ptree

    if spec.get("tree"):
        errs = ptree.validate(spec["tree"])
        acts = ptree.activities(spec["tree"]) if not errs else []
        if len(set(acts)) != len(acts):
            errs.append("each activity may appear once in the model (duplicate labels are not supported)")
        return errs
    errs = []
    steps = spec.get("steps") or []
    if not steps:
        errs.append("model needs at least one step")
    names = [s.get("activity", "") for s in steps]
    if any(not n for n in names):
        errs.append("step names must be non-empty")
    if len(set(names)) != len(names):
        errs.append("each activity may appear once; use a tree model to allow loops")
    return errs


def align(trace: tuple[str, ...], steps: list[dict]) -> tuple[list[tuple[str, str]], int]:
    """Optimal alignment of a trace against a sequence model with optional steps (unit costs).

    Exact dynamic programme over (trace position, model position). Skipping an optional step is free.
    Optimal alignments are not unique; ties resolve as synchronous > model move > log move so the
    explanation is stable.
    """
    n, m = len(trace), len(steps)
    inf = 10**9
    f = [[inf] * (m + 1) for _ in range(n + 1)]
    f[n][m] = 0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            best = inf
            if i < n and j < m and trace[i] == steps[j]["activity"]:
                best = min(best, f[i + 1][j + 1])
            if j < m:
                best = min(best, f[i][j + 1] + (1 if steps[j].get("required", True) else 0))
            if i < n:
                best = min(best, f[i + 1][j] + 1)
            f[i][j] = best
    moves, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and trace[i] == steps[j]["activity"] and f[i + 1][j + 1] == f[i][j]:
            moves.append((trace[i], trace[i]))
            i, j = i + 1, j + 1
        elif j < m and f[i][j + 1] + (1 if steps[j].get("required", True) else 0) == f[i][j]:
            if steps[j].get("required", True):
                moves.append((">>", steps[j]["activity"]))
            j += 1
        else:
            moves.append((trace[i], ">>"))
            i += 1
    return moves, f[0][0]


def _r4pm_costs(traces: list[tuple[str, ...]], steps: list[dict]) -> list[int] | None:
    """Cross-check with r4pm (MIT/Apache-2.0) A* alignments on the equivalent Petri net, if installed."""
    try:
        from r4pm import conformance as rc
    except ImportError:
        return None
    trans = []
    for i, s in enumerate(steps):
        trans.append({"label": s["activity"], "name": f"t{i}", "inputs": [[i, 1]], "outputs": [[i + 1, 1]]})
        if not s.get("required", True):
            trans.append({"label": None, "name": f"skip{i}", "inputs": [[i, 1]], "outputs": [[i + 1, 1]]})
    net = {"places": [{"name": f"p{i}"} for i in range(len(steps) + 1)], "transitions": trans,
           "initial_marking": {"0": 1}, "final_marking": {str(len(steps)): 1}}
    try:
        res = rc.alignments([list(t) for t in traces], net, num_threads=1, progress=False)
        return [int(r["cost"]) for r in res]
    except Exception:
        return None


def conformance(events: list[Ev], spec: dict) -> dict:
    """Alignment-based conformance of each observed variant against the reviewed model.

    A model move on a required step means the step was *not logged*. That is an observation about the
    log; whether the step was actually skipped is a human finding recorded separately.
    """
    from . import ptree

    if not ptree.is_sequence_spec(spec):
        return conformance_tree(events, spec)
    steps = spec["steps"]
    ends = spec.get("end_activities") or [steps[-1]["activity"]]
    cases = build_cases(events, ends)
    done = [c for c in cases if c.status == "completed"]
    required = {s["activity"] for s in steps if s.get("required", True)}
    names = [s["activity"] for s in steps]
    by_var: dict[tuple, list[Case]] = defaultdict(list)
    for c in done:
        by_var[c.trace].append(c)
    ordered = sorted(by_var.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    r4 = _r4pm_costs([t for t, _ in ordered], steps)
    out_variants = []
    dev_types: dict[str, dict] = {}
    conforming = 0
    agree = True
    for k, (trace, cs) in enumerate(ordered):
        moves, cost = align(trace, steps)
        if r4 is not None and r4[k] != cost:
            agree = False
        log_only = [a for a, b in moves if b == ">>"]
        model_only = [b for a, b in moves if a == ">>"]
        cnt = Counter(trace)
        devs = []
        for act in sorted(set(log_only) & set(model_only)):
            devs.append({"type": "out_of_order", "activity": act,
                         "explanation": f"'{act}' was logged, but not at its place in the reviewed order."})
        for act in sorted(set(model_only) - set(log_only)):
            devs.append({"type": "required_step_not_logged", "activity": act,
                         "explanation": f"No '{act}' event exists in the log for these cases. The log cannot say whether the step was skipped or just not recorded."})
        for act in sorted(set(log_only) - set(model_only)):
            if act in names and cnt[act] > 1:
                devs.append({"type": "repeated_step", "activity": act,
                             "explanation": f"'{act}' was logged {cnt[act]} times; the reviewed model allows one."})
            else:
                devs.append({"type": "unmodelled_step", "activity": act,
                             "explanation": f"'{act}' is not part of the reviewed model."})
        ok = cost == 0
        if ok:
            conforming += len(cs)
        for d in devs:
            t = dev_types.setdefault(f"{d['type']}:{d['activity']}", {"type": d["type"], "activity": d["activity"], "cases": 0, "examples": [], "explanation": d["explanation"]})
            t["cases"] += len(cs)
            t["examples"] = (t["examples"] + [c.alias for c in cs])[:5]
        denom = len(trace) + len(required)
        out_variants.append({
            "id": variant_id(trace), "activities": list(trace), "cases": len(cs), "conforming": ok,
            "cost": q("calculated", cost, "moves", "optimal alignment cost, unit costs"),
            "fitness": q("calculated", 1.0 - cost / denom if denom else 1.0, "ratio", "1 - cost / (trace length + required steps)"),
            "deviations": devs,
            "alignment": [{"log": a, "model": b} for a, b in moves],
            "step_marks": {s: ("ok" if cnt[s] == 1 else "missing" if cnt[s] == 0 else "repeat") for s in names},
            "example_cases": [c.alias for c in cs[:5]],
        })
    n = len(done)
    missing_req = sorted({d["activity"] for v in out_variants for d in v["deviations"] if d["type"] == "required_step_not_logged"})
    return {
        "algorithm": "in-house optimal alignment (dynamic programme) on a sequence model with optional steps",
        "model_kind": "sequence", "model_notation": ptree.notation(ptree.from_steps(steps)), "precision": None,
        "valid_alternative_paths": sum(1 for v in out_variants if v["conforming"]),
        "cross_check": {"engine": "r4pm A* alignments" if r4 is not None else None,
                        "costs_agree": agree if r4 is not None else None,
                        "note": None if r4 is not None else "r4pm not installed; no cross-check was run"},
        "model_steps": steps,
        "completed_cases": q("observed", n, "cases", "completed cases"),
        "conforming_cases": q("calculated", conforming, "cases", "cases whose variant aligns with zero cost"),
        "case_coverage": q("calculated", conforming / n if n else 0.0, "ratio", "conforming / completed"),
        "variants": out_variants,
        "deviation_types": sorted(dev_types.values(), key=lambda d: (-d["cases"], d["type"], d["activity"])),
        "required_steps": sorted(required),
        "required_steps_with_missing_log": missing_req,
        "incomplete_cases_excluded": sum(1 for c in cases if c.status == "incomplete"),
        "quarantined_cases_excluded": sum(1 for c in cases if c.status == "quarantined"),
        "note": "'required_step_not_logged' is a fact about the event log. It becomes 'verified noncompliance' only through a recorded human finding.",
    }


def conformance_tree(events: list[Ev], spec: dict) -> dict:
    """Conformance against a reviewed process tree (branches, loops, optional and parallel steps).

    Alignments are r4pm A* on the tree's Petri net. Deviation kinds: a required step with no logged
    event, an activity outside the model, an activity logged at an invalid position, and an
    occurrence the model does not allow (repeat). Paths that fit are valid alternatives, not deviations.
    """
    from . import ptree

    tree = spec["tree"]
    alphabet = set(ptree.activities(tree))
    required = ptree.mandatory(tree)
    ends = spec.get("end_activities") or infer_end_activities(events)
    cases = build_cases(events, ends)
    done = [c for c in cases if c.status == "completed"]
    by_var: dict[tuple, list[Case]] = defaultdict(list)
    for c in done:
        by_var[c.trace].append(c)
    ordered = sorted(by_var.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    base = {"model_kind": "tree", "model_notation": ptree.notation(tree), "model_tree": tree, "model_steps": [{"activity": a_, "required": a_ in required} for a_ in ptree.activities(tree)],
            "required_steps": sorted(required), "incomplete_cases_excluded": sum(1 for c in cases if c.status == "incomplete"),
            "quarantined_cases_excluded": sum(1 for c in cases if c.status == "quarantined"),
            "note": "'required_step_not_logged' is a fact about the event log. It becomes 'verified noncompliance' only through a recorded human finding."}
    al = ptree.align_many([t for t, _ in ordered], tree)
    if al is None:
        return {**base, "skipped": True, "reason": "Conformance against a branching model needs the r4pm package, which is not installed or failed."}
    out_variants, dev_types, conforming = [], {}, 0
    for (trace, cs), r in zip(ordered, al, strict=True):
        moves = r["moves"]
        log_only = [a_ for a_, b_ in moves if b_ == ">>"]
        model_only = [b_ for a_, b_ in moves if a_ == ">>"]
        cnt = Counter(trace)
        devs = []
        for act in sorted(set(log_only)):
            if act not in alphabet:
                devs.append({"type": "unmodelled_step", "activity": act, "explanation": f"'{act}' is not part of the reviewed model."})
            elif act in model_only:
                devs.append({"type": "out_of_order", "activity": act, "explanation": f"'{act}' was logged, but at a position the reviewed model does not allow."})
            elif cnt[act] > 1:
                devs.append({"type": "repeated_step", "activity": act, "explanation": f"'{act}' was logged {cnt[act]} times; the reviewed model does not allow that many on this path."})
            else:
                devs.append({"type": "step_not_allowed_on_this_path", "activity": act, "explanation": f"'{act}' is in the model but not on the path this case took (for example, the other branch of a choice was also taken)."})
        for act in sorted(set(model_only) - set(log_only)):
            devs.append({"type": "required_step_not_logged", "activity": act,
                         "explanation": f"The model requires '{act}' on this path and no matching event exists in the log. The log cannot say whether the step was skipped or just not recorded."})
        ok = r["cost"] == 0
        if ok:
            conforming += len(cs)
        for d in devs:
            t = dev_types.setdefault(f"{d['type']}:{d['activity']}", {"type": d["type"], "activity": d["activity"], "cases": 0, "examples": [], "explanation": d["explanation"]})
            t["cases"] += len(cs)
            t["examples"] = (t["examples"] + [c.alias for c in cs])[:5]
        out_variants.append({"id": variant_id(trace), "activities": list(trace), "cases": len(cs), "conforming": ok,
                             "cost": q("calculated", r["cost"], "moves", "optimal alignment cost (r4pm A*), unit costs"),
                             "fitness": q("calculated", r["fitness"], "ratio", "r4pm alignment fitness"),
                             "deviations": devs, "alignment": [{"log": a_, "model": b_} for a_, b_ in moves],
                             "step_marks": {s_: ("missing" if s_ in model_only and s_ not in log_only else "repeat" if s_ in log_only else "ok" if cnt[s_] else "unused") for s_ in ptree.activities(tree)},
                             "example_cases": [c.alias for c in cs[:5]]})
    n = len(done)
    ql = ptree.quality([list(c.trace) for c in done], tree) if n else {"fitness": None, "precision": None}
    return {**base, "skipped": False, "algorithm": "r4pm A* alignments on the Petri net of the reviewed process tree",
            "cross_check": {"engine": None, "costs_agree": None, "note": "r4pm is the alignment engine for tree models; expected costs are checked by hand-prepared tests"},
            "completed_cases": q("observed", n, "cases", "completed cases"),
            "conforming_cases": q("calculated", conforming, "cases", "cases whose variant aligns with zero cost"),
            "case_coverage": q("calculated", conforming / n if n else 0.0, "ratio", "conforming / completed"),
            "log_fitness": ql.get("fitness"), "precision": ql.get("precision"),
            "valid_alternative_paths": sum(1 for v in out_variants if v["conforming"]),
            "variants": out_variants, "deviation_types": sorted(dev_types.values(), key=lambda d: (-d["cases"], d["type"], d["activity"])),
            "required_steps_with_missing_log": sorted({d["activity"] for v in out_variants for d in v["deviations"] if d["type"] == "required_step_not_logged"})}


def discover_model(events: list[Ev], end_activities: list[str], noise: float = 0.0) -> dict:
    from . import ptree

    done = [c for c in build_cases(events, end_activities or infer_end_activities(events)) if c.status == "completed"]
    return ptree.discover([c.trace for c in done], noise)


# ---------------------------------------------------------------- cohort comparability
def cohort_check(per_case: list[dict]) -> dict:
    """Compare affected and unaffected cases on available attributes and start period.

    Flags attributes whose share differs by more than 10 percentage points as potential confounders,
    and builds a matched comparison (same attribute stratum) of cycle time.
    """
    aff = [p for p in per_case if p["repeats"] > 0]
    una = [p for p in per_case if p["repeats"] == 0]
    attrs = sorted({k for p in per_case for k in p["attrs"]})
    mix = []
    flags = []
    for a in attrs:
        vals = sorted({p["attrs"].get(a, "") for p in per_case})
        for v in vals:
            sa = sum(1 for p in aff if p["attrs"].get(a) == v) / len(aff) if aff else 0.0
            su = sum(1 for p in una if p["attrs"].get(a) == v) / len(una) if una else 0.0
            row = {"attribute": a, "value": v, "affected_share": sa, "unaffected_share": su, "difference": sa - su}
            mix.append(row)
            if abs(sa - su) > 0.10:
                flags.append({"attribute": a, "value": v, "difference": sa - su})
    if per_case:
        starts = sorted(p["start"] for p in per_case)
        mid = starts[len(starts) // 2]
        sa = sum(1 for p in aff if p["start"] >= mid) / len(aff) if aff else 0.0
        su = sum(1 for p in una if p["start"] >= mid) / len(una) if una else 0.0
        mix.append({"attribute": "start period", "value": "second half", "affected_share": sa, "unaffected_share": su, "difference": sa - su})
        if abs(sa - su) > 0.10:
            flags.append({"attribute": "start period", "value": "second half", "difference": sa - su})
    strata: dict[tuple, dict[str, list[float]]] = defaultdict(lambda: {"a": [], "u": []})
    for p in per_case:
        strata[tuple(sorted(p["attrs"].items()))]["a" if p["repeats"] else "u"].append(p["cycle_h"])
    diffs, weights, matched, unmatched = [], [], 0, 0
    for s in strata.values():
        if s["a"] and s["u"]:
            diffs.append(statistics.fmean(s["a"]) - statistics.fmean(s["u"]))
            weights.append(len(s["a"]))
            matched += len(s["a"])
        else:
            unmatched += len(s["a"])
    md = sum(d * w for d, w in zip(diffs, weights, strict=True)) / sum(weights) if weights else None
    return {
        "affected": len(aff), "unaffected": len(una), "mix": mix, "confounder_flags": flags,
        "matched": {
            "matched_affected_cases": matched, "unmatched_affected_cases": unmatched, "strata": len(strata),
            "mean_cycle_difference_h": q("calculated", md, "hours", "weighted mean over strata of mean(affected cycle) - mean(unaffected cycle)"),
        },
        "caveat": "Attribute balance only covers attributes present in the log. Unlogged differences between cohorts remain possible.",
    }
