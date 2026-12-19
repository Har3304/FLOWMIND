"""Synthetic benchmark: FLOWMIND pipeline versus a frequency-only report on identical logs.

Everything here is synthetic. Results describe behaviour on generated logs with injected noise, not
customer data. Run: python scripts/benchmark.py  (writes docs/verification/benchmark_raw.json)
"""
import csv
import io
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from flowmind import demo, engine, ingest, sim  # noqa: E402
from flowmind.security import pseudonym  # noqa: E402

SEEDS = list(range(1, 31))
SECRET = "bench"
ASSUMED_FRACTION = 0.5


def frequency_only(rows):
    """Baseline: counts on raw rows. No duplicate handling, no completion rule, no durations."""
    cases = defaultdict(list)
    for r in rows:
        cases[r["order_id"]].append((r["event_time"], r["step"]))
    seqs = Counter(tuple(s for _, s in sorted(v)) for v in cases.values())
    rework = {c for c, v in cases.items() if sum(1 for _, s in v if s == "Approve") > 1}
    return {"variants": len(seqs), "rework_cases": rework, "completed": set(cases)}


def one(seed):
    rng = random.Random(seed)
    n, k, h, m, dup = 120, rng.randrange(5, 41), rng.choice([12, 24, 36, 48, 72]), rng.randrange(0, 11), rng.randrange(0, 13)
    text = demo.generate_orders_csv(seed=seed, n_orders=n, n_rework=k, extra_hours=h, incomplete=m)
    rows = list(csv.DictReader(io.StringIO(text)))
    rows += [dict(rng.choice(rows)) for _ in range(dup)]  # exact duplicate rows, as a double export would create
    rng.shuffle(rows)
    # ground truth from the generator's own output, before noise
    clean = defaultdict(list)
    for r in csv.DictReader(io.StringIO(text)):
        clean[r["order_id"]].append((datetime.fromisoformat(r["event_time"]), r["step"]))
    true_completed = {c for c, v in clean.items() if sorted(v)[-1][1] == "Close"}
    true_rework = {c for c in true_completed if sum(1 for _, s in clean[c] if s == "Approve") > 1}
    true_variants = len({tuple(s for _, s in sorted(clean[c])) for c in true_completed})
    p = ingest.process_rows(rows, demo.DEMO_MAPPING, [], SECRET)
    a = engine.analyze(p.events, ["Close"])
    alias = {pseudonym(SECRET, c, "C"): c for c in clean}
    fm_rework = {alias[x["case"]] for x in a["per_case"] if x["repeats"]}
    fm_completed = {alias[x["case"]] for x in a["per_case"]}
    base = frequency_only(rows)

    def pr(found, truth):
        tp = len(found & truth)
        return tp, len(found), len(truth)

    def coverage(completed_set):  # cases put in the right bucket (completed vs not) / all cases
        return sum(1 for c in clean if (c in completed_set) == (c in true_completed)), len(clean)

    # holdout: a later period where the change removed an unknown share of the wait
    f_true = rng.uniform(0.3, 0.7)
    later = demo.generate_orders_csv(seed=seed + 1000, n_orders=n, n_rework=k, extra_hours=h * (1 - f_true), start="2026-11-01T08:00:00", prefix="H")
    fa = engine.analyze(ingest.process_rows(list(csv.DictReader(io.StringIO(later))), demo.DEMO_MAPPING, [], SECRET).events, ["Close"], "Approve")
    s = sim.simulate_policy(a, {"kind": "reduce_rework_wait", "fraction": ASSUMED_FRACTION}, ["Approve"], n_boot=50)
    cmp_ = sim.compare_followup(s, fa)
    obs = cmp_["observed_extra_h_per_affected_case"]["value"]
    return {"seed": seed, "config": {"orders": n, "rework": k, "extra_hours": h, "incomplete": m, "duplicate_rows": dup, "true_fraction_removed": f_true},
            "truth": {"variants": true_variants, "rework": len(true_rework), "completed": len(true_completed)},
            "flowmind": {"variants": len(a["variants"]), "rework": pr(fm_rework, true_rework), "coverage": coverage(fm_completed), "holdout_ape": abs(cmp_["projected_extra_h_per_affected_case"]["value"] - obs) / obs},
            "frequency_only": {"variants": base["variants"], "rework": pr(base["rework_cases"], true_rework), "coverage": coverage(base["completed"]), "holdout_ape": abs(h - obs) / obs}}


def main():
    rows = [one(s) for s in SEEDS]
    out = {"synthetic": True, "seeds": SEEDS, "assumed_fraction": ASSUMED_FRACTION, "n_logs": len(rows), "summary": {}, "rows": rows}
    for m in ("flowmind", "frequency_only"):
        tp = sum(r[m]["rework"][0] for r in rows)
        found = sum(r[m]["rework"][1] for r in rows)
        truth = sum(r[m]["rework"][2] for r in rows)
        cn = sum(r[m]["coverage"][0] for r in rows)
        cd = sum(r[m]["coverage"][1] for r in rows)
        vok = sum(1 for r in rows if r[m]["variants"] == r["truth"]["variants"])
        apes = sorted(r[m]["holdout_ape"] for r in rows)
        out["summary"][m] = {
            "variant_count_accuracy": {"numerator": vok, "denominator": len(rows), "unit": "logs with the exact variant count"},
            "rework_recall": {"numerator": tp, "denominator": truth, "unit": "true rework cases found"},
            "rework_precision": {"numerator": tp, "denominator": found, "unit": "flagged cases that are true rework"},
            "case_coverage": {"numerator": cn, "denominator": cd, "unit": "cases classified completed/not completed correctly"},
            "holdout_abs_pct_error": {"mean": sum(apes) / len(apes), "median": apes[len(apes) // 2], "max": apes[-1], "n": len(apes), "unit": "ratio, per held-out log"},
        }
    Path(__file__).resolve().parents[1].joinpath("docs/verification/benchmark_raw.json").write_text(json.dumps(out, indent=1))
    for m, s in out["summary"].items():
        print(m, {k: (f"{v['numerator']}/{v['denominator']}" if "numerator" in v else f"mean {v['mean']:.3f} median {v['median']:.3f} max {v['max']:.3f}") for k, v in s.items()})


if __name__ == "__main__":
    main()
