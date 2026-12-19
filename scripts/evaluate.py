"""Harder evaluation. Ground truth comes from process trees written out here by hand and from a trace
sampler and a language enumerator that live in this file only (they share no code with the engine or
with r4pm). Compares, on identical inputs: (a) FLOWMIND deterministic analysis, (b) a simple
directly-follows baseline, (c) the adaptive investigation with the offline rule planner.

Run: python scripts/evaluate.py [path/to/public.xes]   -> docs/verification/evaluation_raw.json
No model provider is called. Everything except the optional public log is synthetic.
"""
import csv
import io
import json
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import itertools

from flowmind import agent, demo, engine, ingest, ptree, sim

A = lambda x: {"act": x}
OP = lambda o, *k: {"op": o, "children": list(k)}
TRUTH = {
    "sequence": OP("seq", A("a"), A("b"), A("c"), A("d")),
    "choice": OP("seq", A("a"), OP("xor", A("b"), A("c")), A("d")),
    "parallel": OP("seq", A("a"), OP("and", A("b"), A("c")), A("d")),
    "loop": OP("seq", A("a"), OP("loop", A("b"), A("r")), A("d")),
    "optional": OP("seq", A("a"), OP("opt", A("b")), A("c"), A("d")),
    "claims": OP("seq", A("register"), OP("loop", OP("seq", A("check"), A("decide")), A("reopen")), OP("xor", A("pay"), OP("seq", A("reject"), OP("opt", A("appeal")))), A("archive")),
    "onboarding": OP("seq", A("apply"), OP("and", A("id check"), A("credit check"), OP("opt", A("reference"))), OP("xor", A("approve"), A("decline")), A("notify")),
}


def sample(t, rng, loop_p=0.3):
    if "act" in t:
        return [t["act"]]
    if t.get("tau"):
        return []
    o, k = t["op"], t["children"]
    if o == "seq":
        return [x for c in k for x in sample(c, rng, loop_p)]
    if o == "xor":
        return sample(rng.choice(k), rng, loop_p)
    if o == "opt":
        return sample(k[0], rng, loop_p) if rng.random() < 0.5 else []
    if o == "loop":
        out = sample(k[0], rng, loop_p)
        while rng.random() < loop_p and len(out) < 40:
            out += sample(k[1], rng, loop_p) + sample(k[0], rng, loop_p)
        return out
    parts = [sample(c, rng, loop_p) for c in k]  # and: random interleaving
    out = []
    while any(parts):
        p = rng.choice([p for p in parts if p])
        out.append(p.pop(0))
    return out


def language(t, max_loop=3, cap=20000):
    """All traces of the tree with at most max_loop repetitions. Independent membership oracle."""
    def L(n):
        if "act" in n:
            return {(n["act"],)}
        if n.get("tau"):
            return {()}
        o, k = n["op"], n["children"]
        if o == "xor":
            return set().union(*(L(c) for c in k))
        if o == "opt":
            return L(k[0]) | {()}
        if o == "seq":
            acc = {()}
            for c in k:
                acc = {x + y for x in acc for y in L(c)}
            return acc
        if o == "loop":
            body, redo = L(k[0]), L(k[1])
            acc, cur = set(body), set(body)
            for _ in range(max_loop):
                cur = {x + r + b for x in cur for r in redo for b in body}
                acc |= cur
            return acc
        acc = {()}
        for c in k:
            acc = {z for x in acc for y in L(c) for z in shuffles(x, y)}
            if len(acc) > cap:
                raise ValueError("language too large")
        return acc
    return L(t)


def shuffles(x, y):
    if not x or not y:
        return {x + y}
    return {(x[0],) + s for s in shuffles(x[1:], y)} | {(y[0],) + s for s in shuffles(x, y[1:])}


def corrupt(tr, rng, alphabet):
    kind = rng.choice(["missing", "unmodelled", "swap", "repeat"])
    tr = list(tr)
    if kind == "missing" and len(tr) > 2:
        del tr[rng.randrange(1, len(tr) - 1)]
    elif kind == "unmodelled":
        tr.insert(rng.randrange(1, len(tr)), "zz-unknown")
    elif kind == "swap" and len(tr) > 3:
        i = rng.randrange(1, len(tr) - 2)
        tr[i], tr[i + 1] = tr[i + 1], tr[i]
    else:
        i = rng.randrange(1, len(tr) - 1) if len(tr) > 2 else 0
        tr.insert(i, tr[i])
        kind = "repeat"
    return tuple(tr), kind


def to_rows(traces, rng, ties=0, dups=0, incomplete=0, end=None):
    rows, t0 = [], datetime(2026, 9, 1, 8)
    for ci, tr in enumerate(traces):
        t = t0 + timedelta(hours=2 * ci)
        tied = ci < ties and len(tr) > 2
        cut = ci >= len(traces) - incomplete
        for i, a in enumerate(tr[:-1] if cut else tr):
            if not (tied and i == 2):
                t += timedelta(minutes=rng.randrange(5, 240))
            rows.append({"order_id": f"E{ci:04d}", "step": a, "status": "complete", "event_time": t.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": "UTC", "handled_by": f"u{rng.randrange(4)}", "region": "N", "priority": "s"})
    rows += [dict(rng.choice(rows)) for _ in range(dups)]
    rng.shuffle(rows)
    return rows


MAP = {**demo.DEMO_MAPPING, "attributes": []}


def dfg_model(traces):
    return {(a, b) for t in traces for a, b in itertools.pairwise(t)}, {t[0] for t in traces if t}, {t[-1] for t in traces if t}


def dfg_accepts(m, t):
    pairs, s, e = m
    return bool(t) and t[0] in s and t[-1] in e and all(p in pairs for p in itertools.pairwise(t))


def discovery_and_conformance(seeds=range(1, 6)):
    out = []
    for name, tree in TRUTH.items():
        lang = language(tree)
        end = sample(tree, random.Random(0))[-1]
        for seed in seeds:
            rng = random.Random(seed * 7919 + len(name))
            train = [tuple(sample(tree, rng)) for _ in range(150)]
            rows = to_rows(train, rng, ties=4, dups=6, incomplete=5)
            p = ingest.process_rows(rows, {**MAP, "end_activities": [end]}, [], "eval")
            a = engine.analyze(p.events, [end])
            cases = [c for c in engine.build_cases(p.events, [end]) if c.status == "completed"]
            d = ptree.discover([c.trace for c in cases])
            base = dfg_model([c.trace for c in cases])
            # held-out: fresh valid traces and labelled invalid ones, judged by the independent oracle
            rng2 = random.Random(seed * 104729 + 1)
            valid = {tuple(sample(tree, rng2)) for _ in range(200)}
            valid = {t for t in valid if t in lang}
            invalid, kinds = set(), {}
            tries = 0
            while len(invalid) < 60 and tries < 3000:  # small models have fewer than 60 distinct corruptions
                tries += 1
                t, k = corrupt(sample(tree, rng2), rng2, None)
                if t not in lang and t[-1] == end:
                    invalid.add(t)
                    kinds[t] = k
            vl, il = sorted(valid), sorted(invalid)
            dal = ptree.align_many(vl + il, d["tree"])
            dv = sum(1 for r in dal[: len(vl)] if r["cost"] == 0)
            di = sum(1 for r in dal[len(vl):] if r["cost"] > 0)
            bv, bi = sum(1 for t in vl if dfg_accepts(base, t)), sum(1 for t in il if not dfg_accepts(base, t))
            # conformance against the TRUE reviewed model on labelled cases
            c = engine.conformance(ingest.process_rows(to_rows(vl + il, random.Random(seed)), {**MAP, "end_activities": [end]}, [], "eval").events, {"tree": tree, "end_activities": [end]})
            verdict = {tuple(v["activities"]): v for v in c["variants"]}
            conf_ok = sum(1 for t in vl if verdict[t]["conforming"]) + sum(1 for t in il if not verdict[t]["conforming"])
            want = {"missing": "required_step_not_logged", "unmodelled": "unmodelled_step", "swap": "out_of_order", "repeat": "repeated_step"}
            kind_ok = sum(1 for t in il if want[kinds[t]] in {x["type"] for x in verdict[t]["deviations"]})
            true_completed = [t for i, t in enumerate(train) if not (i >= len(train) - 5) and not (i < 4 and len(t) > 2)]
            true_rework = sum(1 for t in true_completed if max(Counter(t).values()) > 1)
            found_rework = sum(1 for c_ in cases if max(Counter(c_.trace).values()) > 1)
            out.append({"structure": name, "seed": seed, "truth_operators": ptree.operators(tree), "found_operators": d["operators"], "structure_match": ptree.operators(tree) == d["operators"],
                        "discovery": {"valid_accepted": [dv, len(vl)], "invalid_rejected": [di, len(il)]}, "dfg_baseline": {"valid_accepted": [bv, len(vl)], "invalid_rejected": [bi, len(il)]},
                        "variants": {"found": len(a["variants"]), "truth": len(set(true_completed)), "raw_rows_count": len({tuple(r["step"] for r in sorted((x for x in rows if x["order_id"] == oid), key=lambda r: r["event_time"])) for oid in {x["order_id"] for x in rows}})},
                        "conformance": {"verdict_correct": [conf_ok, len(vl) + len(il)], "kind_correct": [kind_ok, len(il)]},
                        "rework": {"found": found_rework, "truth": true_rework}, "quarantined": a["cases"]["quarantined"]["value"], "incomplete": a["cases"]["incomplete"]["value"]})
    return out


def scenario_rows(kind, seed):
    rng = random.Random(seed)
    if kind == "loop":
        rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=seed, n_orders=120, n_rework=rng.randrange(18, 36), extra_hours=rng.choice([24, 36, 48, 72])))))
    elif kind == "none":
        rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=seed, n_orders=120, n_rework=0))))
    elif kind == "slow_step":
        rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=seed, n_orders=120, n_rework=0))))
        for r in rows:
            if r["step"] in ("Fulfill", "Close"):
                r["event_time"] = (datetime.fromisoformat(r["event_time"]) + timedelta(hours=60 + rng.randrange(0, 20))).strftime("%Y-%m-%dT%H:%M:%S")
    else:  # cohort: two looping cases only, but one region is far slower for unrelated reasons
        rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=seed, n_orders=120, n_rework=2, extra_hours=6))))
        slow = rng.choice(demo.REGIONS)
        for r in rows:
            if r["region"] == slow and r["step"] in ("Fulfill", "Close"):
                r["event_time"] = (datetime.fromisoformat(r["event_time"]) + timedelta(hours=50)).strftime("%Y-%m-%dT%H:%M:%S")
    return rows


EXPECT = {"loop": (True, "loop_wait"), "none": (False, None), "slow_step": (False, "slow_step"), "cohort": (False, "cohort")}


def recommendations(seeds=range(1, 11)):
    out = []
    for kind in EXPECT:
        for seed in seeds:
            rows = scenario_rows(kind, seed * 31 + 5)
            p = ingest.process_rows(rows, demo.DEMO_MAPPING, [], "eval")
            a = engine.analyze(p.events, ["Close"])
            change, cause = EXPECT[kind]
            # (a) deterministic pipeline: proposes a loop change whenever any loop exists (its documented rule)
            det_change = bool(a["rework"]["activity"] and a["rework"]["affected_cases"]["value"])
            # (b) baseline: frequency-only rule of thumb, rework share above 10%
            base_change = a["rework"]["affected_share"]["value"] > 0.10
            # (c) adaptive investigation, offline planner
            t0 = time.perf_counter()
            inv = agent.Investigation(p.events, ["Close"], demo.DEMO_MODEL, ["reduce_rework_wait", "cap_rework_wait"], "Why are some orders slow, and what should we change?", stats=p.stats)
            st = agent.investigate(inv, agent.RulePlanner())
            ms = (time.perf_counter() - t0) * 1000
            sup = {h["kind"] for h in st["hypotheses"] if h["status"] == "supported"}
            ag_change = st["recommendation"]["decision"] == "trial_change"
            out.append({"scenario": kind, "seed": seed, "expected_change": change, "expected_cause": cause,
                        "deterministic": {"recommends_change": det_change, "action_correct": det_change == change, "cause_correct": (cause == "loop_wait" and det_change) or (cause is None and not det_change)},
                        "baseline": {"recommends_change": base_change, "action_correct": base_change == change, "cause_correct": (cause == "loop_wait" and base_change) or (cause is None and not base_change)},
                        "agentic": {"recommends_change": ag_change, "action_correct": ag_change == change, "cause_correct": (cause in sup) if cause else not sup, "supported": sorted(sup),
                                    "steps": len(st["steps"]), "ms": ms, "model_calls": st["usage"]["model_calls"], "tokens": st["usage"]["tokens_in"] + st["usage"]["tokens_out"], "evidence_requests": len(st["evidence_requests"])}})
    return out


def simulation_error(seeds=range(1, 21)):
    """Heterogeneous loop waits (log-normal) and an unknown true effect; the assumption is fixed at 50% beforehand."""
    out = []
    for seed in seeds:
        rng = random.Random(seed)
        rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=seed, n_orders=150, n_rework=30, extra_hours=48))))
        ids = sorted({r["order_id"] for r in rows})
        shift = {i: rng.lognormvariate(0, 0.6) for i in ids}
        true_f = rng.uniform(0.2, 0.8)
        later = []
        for r in rows:
            later.append(dict(r))
        first = {}
        for r in sorted(rows, key=lambda r: r["event_time"]):
            if r["step"] == "Approve":
                first.setdefault(r["order_id"], r["event_time"])

        def stretch(rs, factor, first=first, shift=shift):
            """Scale each looping case's span to 48 h x its own factor x `factor`; later events move with it."""
            seen = Counter()
            for r in sorted(rs, key=lambda r: (r["order_id"], r["event_time"])):
                t, f0 = datetime.fromisoformat(r["event_time"]), datetime.fromisoformat(first[r["order_id"]])
                if t > f0:
                    seen[r["order_id"]] += 1
                    moved = t + timedelta(hours=48 * shift[r["order_id"]] * factor - 48)
                    r["event_time"] = max(moved, f0 + timedelta(minutes=seen[r["order_id"]])).strftime("%Y-%m-%dT%H:%M:%S")

        loopers = {o for o, c in Counter(r["order_id"] for r in rows if r["step"] == "Approve").items() if c > 1}
        stretch([r for r in rows if r["order_id"] in loopers], 1.0)
        stretch([r for r in later if r["order_id"] in loopers], 1.0 - true_f)
        a = engine.analyze(ingest.process_rows(rows, demo.DEMO_MAPPING, [], "e").events, ["Close"], "Approve")
        fa = engine.analyze(ingest.process_rows(later, demo.DEMO_MAPPING, [], "e").events, ["Close"], "Approve")
        if not a["rework"]["affected_cases"]["value"] or not fa["rework"]["affected_cases"]["value"]:
            continue
        s = sim.simulate_policy(a, {"kind": "reduce_rework_wait", "fraction": 0.5}, ["Approve"], n_boot=50)
        cmp_ = sim.compare_followup(s, fa)
        obs = cmp_["observed_extra_h_per_affected_case"]["value"]
        base_obs = a["rework"]["extra_case_hours"]["value"] / a["rework"]["affected_cases"]["value"]
        out.append({"seed": seed, "true_fraction": true_f, "projected_h": cmp_["projected_extra_h_per_affected_case"]["value"], "observed_h": obs,
                    "ape_simulation": abs(cmp_["projected_extra_h_per_affected_case"]["value"] - obs) / obs, "ape_no_change_baseline": abs(base_obs - obs) / obs})
    return out


def public_log(path):
    data = Path(path).read_bytes()
    t0 = time.perf_counter()
    cols, rows = ingest.parse_xes(data, 200_000)
    m = ingest.suggest_mapping(cols)
    p = ingest.process_rows(rows, m, [], "pub")
    t_ing = time.perf_counter() - t0
    a = engine.analyze(p.events, [])
    cases = [c for c in engine.build_cases(p.events, a["end_activities"]) if c.status == "completed"]
    rng = random.Random(1)
    rng.shuffle(cases)
    half = len(cases) // 2
    train, test = [c.trace for c in cases[:half]], [c.trace for c in cases[half:]]
    res = {"file": Path(path).name, "bytes": len(data), "events": len(p.events), "stats": {k: p.stats[k] for k in ("rows_read", "rows_rejected", "rows_duplicate", "cases_total", "cases_quarantined")},
           "issue_reasons": p.stats["issue_reasons"], "end_activity_assumed": a["end_activities"], "cases": {k: v["value"] for k, v in a["cases"].items()}, "variants_completed": len(a["variants"]),
           "ingest_seconds": t_ing, "models": []}
    base = dfg_model(train)
    res["dfg_baseline_holdout_accept"] = [sum(1 for t in test if dfg_accepts(base, t)), len(test)]
    for noise in (0.0, 0.2, 0.5):
        t1 = time.perf_counter()
        d = ptree.discover(train, noise)
        al = ptree.align_many(sorted(set(test)), d["tree"])
        cost = dict(zip(sorted(set(test)), al, strict=True)) if al else {}
        fit = sum(1 for t in test if cost[t]["cost"] == 0) if al else None
        ql = ptree.quality([list(t) for t in test], d["tree"])
        res["models"].append({"noise": noise, "operators": d["operators"], "activities": len(ptree.activities(d["tree"])), "train_fitness": d["fitness"]["value"], "train_precision": d["precision"]["value"] if d["precision"] else None,
                              "holdout_fitting_cases": [fit, len(test)], "holdout_log_fitness": ql["fitness"]["value"] if ql["fitness"] else None, "holdout_precision": ql["precision"]["value"] if ql["precision"] else None,
                              "seconds": time.perf_counter() - t1})
    t2 = time.perf_counter()
    st = agent.investigate(agent.Investigation(p.events, a["end_activities"], None, ["reduce_rework_wait", "cap_rework_wait"], "Why are some cases slow?", stats=p.stats), agent.RulePlanner())
    res["investigation"] = {"seconds": time.perf_counter() - t2, "steps": [s["tool"] + (":" + s["args"].get("kind", "") if s["args"].get("kind") else "") for s in st["steps"]],
                            "hypotheses": {h["id"]: h["status"] for h in st["hypotheses"]}, "decision": st["recommendation"]["decision"], "evidence_requests": st["evidence_requests"], "rework_activity": a["rework"]["activity"],
                            "affected_share": a["rework"]["affected_share"]["value"]}
    return res


def main():
    t0 = time.perf_counter()
    out = {"synthetic": True, "provider_calls": 0, "discovery_conformance": discovery_and_conformance(), "recommendations": recommendations(), "simulation": simulation_error()}
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        out["public_log"] = public_log(sys.argv[1])
    out["wall_seconds"] = time.perf_counter() - t0
    Path(__file__).resolve().parents[1].joinpath("docs/verification/evaluation_raw.json").write_text(json.dumps(out, indent=1, default=str))
    dc = out["discovery_conformance"]
    S = lambda rows, f: [sum(f(r)[0] for r in rows), sum(f(r)[1] for r in rows)]
    print("structure match", sum(r["structure_match"] for r in dc), "/", len(dc), {n: sum(r["structure_match"] for r in dc if r["structure"] == n) for n in TRUTH})
    print("discovery valid accepted", S(dc, lambda r: r["discovery"]["valid_accepted"]), "invalid rejected", S(dc, lambda r: r["discovery"]["invalid_rejected"]))
    print("dfg baseline valid accepted", S(dc, lambda r: r["dfg_baseline"]["valid_accepted"]), "invalid rejected", S(dc, lambda r: r["dfg_baseline"]["invalid_rejected"]))
    print("variants exact", sum(r["variants"]["found"] == r["variants"]["truth"] for r in dc), "raw-count exact", sum(r["variants"]["raw_rows_count"] == r["variants"]["truth"] for r in dc), "/", len(dc))
    print("conformance verdict", S(dc, lambda r: r["conformance"]["verdict_correct"]), "kind", S(dc, lambda r: r["conformance"]["kind_correct"]), "rework exact", sum(r["rework"]["found"] == r["rework"]["truth"] for r in dc))
    rc = out["recommendations"]
    for m in ("deterministic", "baseline", "agentic"):
        print(m, "action", sum(r[m]["action_correct"] for r in rc), "cause", sum(r[m]["cause_correct"] for r in rc), "/", len(rc), {k: sum(r[m]["action_correct"] and r[m]["cause_correct"] for r in rc if r["scenario"] == k) for k in EXPECT})
    print("agentic ms median", sorted(r["agentic"]["ms"] for r in rc)[len(rc) // 2], "steps", sorted({r["agentic"]["steps"] for r in rc}))
    sm = out["simulation"]
    print("sim APE mean", sum(r["ape_simulation"] for r in sm) / len(sm), "no-change", sum(r["ape_no_change_baseline"] for r in sm) / len(sm), "n", len(sm))
    if "public_log" in out:
        pl = out["public_log"]
        print("public", pl["cases"], "variants", pl["variants_completed"], pl["issue_reasons"], "dfg", pl["dfg_baseline_holdout_accept"])
        for m in pl["models"]:
            print("  noise", m["noise"], m["operators"], "holdout fit", m["holdout_fitting_cases"], "prec", m["holdout_precision"], f"{m['seconds']:.1f}s")
        print("  investigation", pl["investigation"])


if __name__ == "__main__":
    main()
