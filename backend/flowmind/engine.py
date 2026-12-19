"""Process mining calculations. PM4Py does discovery and alignment; arithmetic is plain Python.

Every number returned is tagged with its epistemic kind (see schemas.Q): `observed` values are counts
of logged events, `calculated` values are derived from them by a stated formula. Nothing in this
module estimates or simulates.
"""
from __future__ import annotations

import statistics
import warnings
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


def _pm4py_frame(cases: list[Case]):
    import pandas as pd

    rows = [
        {"case:concept:name": c.alias, "concept:name": e.activity, "time:timestamp": e.ts}
        for c in cases
        for e in c.events
    ]
    df = pd.DataFrame(rows, columns=["case:concept:name", "concept:name", "time:timestamp"])
    df["time:timestamp"] = pd.to_datetime(df["time:timestamp"], utc=True)
    return df


def _pm4py():
    warnings.filterwarnings("ignore")
    import contextlib
    import io

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        import pm4py
    return pm4py


def variant_id(trace: tuple[str, ...]) -> str:
    import hashlib

    return "V-" + hashlib.sha256("\x1f".join(trace).encode()).hexdigest()[:8]


def analyze(events: list[Ev], end_activities: list[str], focus_activity: str | None = None) -> dict:
    """Variants, directly-follows graph, waiting times and rework over completed cases.

    Rework definition (calculated): a case has rework on activity A when A completes more than once.
    Extra case-hours for that case = time from the first to the last completion of A, i.e. the span
    of the loop. It is elapsed case time, not labour time and not a cost.
    """
    # PM4Py (AGPL-3.0) is the default miner. FLOWMIND_MINER=builtin, or PM4Py being absent, uses the
    # in-house trace scan for the graph and variants instead; see docs/licensing.md.
    import os

    pm4py = None
    if os.environ.get("FLOWMIND_MINER", "pm4py") != "builtin":
        try:
            pm4py = _pm4py()
        except ImportError:
            pm4py = None
    miner = "pm4py" if pm4py else "builtin"
    assumed_end = False
    if not end_activities:
        end_activities = infer_end_activities(events)
        assumed_end = True
    cases = build_cases(events, end_activities)
    done = [c for c in cases if c.status == "completed"]
    open_ = [c for c in cases if c.status == "incomplete"]
    quar = [c for c in cases if c.status == "quarantined"]
    n = len(done)

    # --- PM4Py discovery on completed cases
    dfg, starts, ends_ = ({}, {}, {})
    variants_pm = {}
    model_text = ""
    if n and pm4py is None:
        for c in done:
            t = c.trace
            variants_pm[t] = variants_pm.get(t, 0) + 1
            starts[t[0]] = starts.get(t[0], 0) + 1
            ends_[t[-1]] = ends_.get(t[-1], 0) + 1
            for x, y in zip(t, t[1:], strict=False):
                dfg[(x, y)] = dfg.get((x, y), 0) + 1
        model_text = "(process-tree discovery needs PM4Py)"
    elif n:
        df = _pm4py_frame(done)
        dfg, starts, ends_ = pm4py.discover_dfg(df)
        variants_pm = pm4py.get_variants(df)
        try:
            model_text = str(pm4py.discover_process_tree_inductive(df))
        except Exception as e:  # discovery of the model is informative, never blocking
            model_text = f"(inductive miner unavailable: {type(e).__name__})"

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
            "is_loop": back_edges[(a, b)] > 0,
            "loop_count": q("observed", int(back_edges[(a, b)]), "transitions", "trace scan: target already seen in case"),
        })
    act_counts = Counter(e.activity for c in done for e in c.events)
    order: dict[str, list[float]] = defaultdict(list)
    for c in done:
        firsts: dict[str, int] = {}
        for i, e in enumerate(c.events):
            firsts.setdefault(e.activity, i)
        for a, i in firsts.items():
            order[a].append(i)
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
        "discovered_model": {"kind": "calculated", "algorithm": "pm4py inductive miner (process tree)", "tree": model_text},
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
    """Second implementation used by the verifier: no PM4Py, no shared helpers beyond case assembly."""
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
def model_tree(spec: dict) -> str:
    parts = []
    for s in spec["steps"]:
        name = s["activity"].replace("'", "")
        parts.append(f"'{name}'" if s.get("required", True) else f"X( '{name}', tau )")
    return "->( " + ", ".join(parts) + " )" if len(parts) > 1 else parts[0]


def validate_model_spec(spec: dict) -> list[str]:
    errs = []
    steps = spec.get("steps") or []
    if not steps:
        errs.append("model needs at least one step")
    names = [s.get("activity", "") for s in steps]
    if any(not n or "'" in n for n in names):
        errs.append("step names must be non-empty and contain no quote")
    if len(set(names)) != len(names):
        errs.append("each activity may appear once; loops are deviations by definition in this model")
    return errs


def conformance(events: list[Ev], spec: dict) -> dict:
    """Alignment-based conformance (PM4Py) of each observed variant against the reviewed model.

    A model move on a required step means the step was *not logged*. That is an observation about the
    log; whether the step was actually skipped is a human finding recorded separately.
    """
    pm4py = _pm4py()
    ends = spec.get("end_activities") or [spec["steps"][-1]["activity"]]
    cases = build_cases(events, ends)
    done = [c for c in cases if c.status == "completed"]
    required = {s["activity"] for s in spec["steps"] if s.get("required", True)}
    tree = pm4py.parse_process_tree(model_tree(spec))
    net, im, fm = pm4py.convert_to_petri_net(tree)
    by_var: dict[tuple, list[Case]] = defaultdict(list)
    for c in done:
        by_var[c.trace].append(c)
    out_variants = []
    dev_types: dict[str, dict] = {}
    conforming = 0
    import contextlib
    import io

    import pandas as pd

    for trace, cs in sorted(by_var.items(), key=lambda kv: -len(kv[1])):
        df = pd.DataFrame({"case:concept:name": ["v"] * len(trace), "concept:name": list(trace),
                           "time:timestamp": pd.date_range("2000-01-01", periods=len(trace), freq="h", tz="UTC")})
        with contextlib.redirect_stderr(io.StringIO()):
            al = pm4py.conformance_diagnostics_alignments(df, net, im, fm)[0]
        moves = [(a, b) for a, b in al["alignment"] if not (a == ">>" and b is None) and b is not None]
        log_only = [a for a, b in moves if b == ">>"]
        model_only = [b for a, b in moves if a == ">>"]
        devs = []
        for act in sorted(set(log_only) & set(model_only)):
            devs.append({"type": "out_of_order", "activity": act})
        for act in sorted(set(model_only) - set(log_only)):
            devs.append({"type": "required_step_not_logged" if act in required else "optional_step_not_logged", "activity": act})
        for act in sorted(set(log_only) - set(model_only)):
            devs.append({"type": "repeated_step" if Counter(trace)[act] > 1 and act in {s["activity"] for s in spec["steps"]} else "unmodelled_step", "activity": act})
        devs = [d for d in devs if d["type"] != "optional_step_not_logged"]
        ok = not devs
        if ok:
            conforming += len(cs)
        for d in devs:
            key = f"{d['type']}:{d['activity']}"
            t = dev_types.setdefault(key, {"type": d["type"], "activity": d["activity"], "cases": 0, "examples": []})
            t["cases"] += len(cs)
            t["examples"] = (t["examples"] + [c.alias for c in cs])[:5]
        steps = [s["activity"] for s in spec["steps"]]
        cnt = Counter(trace)
        out_variants.append({
            "id": variant_id(trace), "activities": list(trace), "cases": len(cs), "conforming": ok,
            "fitness": q("calculated", float(al["fitness"]), "ratio", "pm4py alignment fitness"),
            "deviations": devs,
            "alignment": [{"log": a, "model": b} for a, b in moves],
            "step_marks": {s: ("ok" if cnt[s] == 1 else "missing" if cnt[s] == 0 else "repeat") for s in steps},
            "example_cases": [c.alias for c in cs[:5]],
        })
    n = len(done)
    approval_guard = [s for s in required if any(d["type"] == "required_step_not_logged" and d["activity"] == s for v in out_variants for d in v["deviations"])]
    return {
        "model_tree": model_tree(spec),
        "algorithm": "pm4py alignments on a Petri net converted from the reviewed process tree",
        "completed_cases": q("observed", n, "cases", "completed cases"),
        "conforming_cases": q("calculated", conforming, "cases", "cases whose variant aligns with zero deviations"),
        "case_coverage": q("calculated", conforming / n if n else 0.0, "ratio", "conforming / completed"),
        "variants": out_variants,
        "deviation_types": sorted(dev_types.values(), key=lambda d: -d["cases"]),
        "required_steps": sorted(required),
        "required_steps_with_missing_log": sorted(approval_guard),
        "incomplete_cases_excluded": sum(1 for c in cases if c.status == "incomplete"),
        "quarantined_cases_excluded": sum(1 for c in cases if c.status == "quarantined"),
        "note": "'required_step_not_logged' is a fact about the event log. It becomes 'verified noncompliance' only through a recorded human finding.",
    }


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
