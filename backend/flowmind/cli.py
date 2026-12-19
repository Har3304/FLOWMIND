"""Offline command line: the same ingest/engine/sim code the API will call. No network requests."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import demo, engine, ingest, sim


def run_file(data: bytes, kind: str, mapping: dict | None, model: dict | None, fraction: float, secret: str = "local") -> dict:
    cols, rows = (ingest.parse_xes if kind == "xes" else ingest.parse_csv)(data, 200_000)
    mapping = mapping or ingest.suggest_mapping(cols)
    errs = ingest.validate_mapping(mapping, cols)
    if errs:
        raise SystemExit("mapping errors: " + "; ".join(errs))
    p = ingest.process_rows(rows, mapping, [], secret)
    a = engine.analyze(p.events, mapping.get("end_activities") or [])
    spec = model or {"steps": [{"activity": n["id"], "required": True} for n in a["nodes"]], "end_activities": a["end_activities"]}
    out = {"ingest": p.stats, "content_hash": p.content_hash, "analysis": a,
           "cohorts": engine.cohort_check(a["per_case"]), "verification": verify(p.events, a)}
    if model:
        out["conformance"] = engine.conformance(p.events, spec)
    if a["rework"]["activity"]:
        req = [s["activity"] for s in spec["steps"] if s.get("required", True)]
        out["simulation"] = sim.simulate_policy(a, {"kind": "reduce_rework_wait", "fraction": fraction}, req)
    return out


def verify(events, a) -> list[dict]:
    r = engine.recount_independent(events, a["end_activities"])
    n = a["cases"]["completed"]["value"]
    checks = [
        ("variant case counts sum to completed cases", sum(v["cases"]["value"] for v in a["variants"]) == n),
        ("variant counts match independent recount", {v["id"]: v["cases"]["value"] for v in a["variants"]} == r["variants"]),
        ("graph edges match independent trace recount", {e["id"]: e["count"]["value"] for e in a["edges"]} == r["edges"]),
    ]
    return [{"check": c, "passed": bool(ok)} for c, ok in checks]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="flowmind")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="generate the 100-order fixture and analyse it")
    d.add_argument("--seed", type=int, default=20261219)
    d.add_argument("--fraction", type=float, default=0.5)
    d.add_argument("--out", type=Path)
    g = sub.add_parser("generate", help="write the synthetic CSV only")
    g.add_argument("--seed", type=int, default=20261219)
    g.add_argument("out", type=Path)
    f = sub.add_parser("analyze", help="analyse your own CSV or XES file")
    f.add_argument("path", type=Path)
    f.add_argument("--mapping", type=Path)
    f.add_argument("--fraction", type=float, default=0.5)
    f.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        a.out.write_text(demo.generate_orders_csv(seed=a.seed))
        return 0
    if a.cmd == "demo":
        res = run_file(demo.generate_orders_csv(seed=a.seed).encode(), "csv", demo.DEMO_MAPPING, demo.DEMO_MODEL, a.fraction)
    else:
        m = json.loads(a.mapping.read_text()) if a.mapping else None
        res = run_file(a.path.read_bytes(), "xes" if a.path.suffix.lower() == ".xes" else "csv", m, None, a.fraction)
    rw = res["analysis"]["rework"]
    print(f"completed cases        {res['analysis']['cases']['completed']['value']}  (observed)")
    print(f"incomplete/quarantined {res['analysis']['cases']['incomplete']['value']}/{res['analysis']['cases']['quarantined']['value']}  (observed, outside completed-cycle metrics)")
    print(f"rework activity        {rw['activity']}")
    print(f"affected cases         {rw['affected_cases']['value']} = {rw['affected_share']['value']:.1%}  (observed / calculated)")
    print(f"activity events        {rw['activity_events']['value']}  (observed)")
    print(f"extra case-hours       {rw['extra_case_hours']['value']:.1f}  (calculated; elapsed time, not labour cost)")
    if "simulation" in res:
        s = res["simulation"]
        lo, hi = s["reduction_interval_95"]["value"]
        print(f"modelled reduction     {s['modeled_reduction_case_hours']['value']:.1f} case-hours  (ESTIMATED; 95% case-bootstrap {lo:.0f}-{hi:.0f})")
    for c in res["verification"]:
        print(f"verify: {'PASS' if c['passed'] else 'FAIL'}  {c['check']}")
    if a.out:
        a.out.write_text(json.dumps(res, indent=1, default=str))
        print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
