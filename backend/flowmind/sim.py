"""Policy simulation. Everything returned here is an estimate (`kind: "estimated"`), never an observation.

The observed analysis is passed in and is not modified. Elapsed case-hours are not labour hours or savings.
"""
from __future__ import annotations

import random

ALLOWED_POLICIES = {"reduce_rework_wait", "cap_rework_wait"}


class PolicyRefused(ValueError):
    pass


def est(value, unit, source):
    return {"kind": "estimated", "value": value, "unit": unit, "source": source}


def simulate_policy(analysis: dict, policy: dict, required_steps: list[str], seed: int = 1, n_boot: int = 500) -> dict:
    """Shorten the rework loop wait for affected cases. No event is removed, so required steps stay."""
    kind = policy.get("kind")
    if kind not in ALLOWED_POLICIES:
        if kind == "skip_activity" and policy.get("activity") in required_steps:
            raise PolicyRefused(f"'{policy.get('activity')}' is a mandatory step and cannot be removed")
        raise PolicyRefused(f"policy '{kind}' is not on the approved list {sorted(ALLOWED_POLICIES)}")
    per = analysis["per_case"]

    def modeled(extra: float) -> float:
        if kind == "reduce_rework_wait":
            f = float(policy.get("fraction", 0.5))
            if not 0.0 <= f <= 1.0:
                raise PolicyRefused("fraction must be between 0 and 1")
            return extra * (1.0 - f)
        cap = float(policy.get("cap_hours", 24.0))
        if cap < 0:
            raise PolicyRefused("cap_hours must be non-negative")
        return min(extra, cap)

    rows = []
    for p in per:
        m = modeled(p["extra_h"]) if p["repeats"] else p["extra_h"]
        rows.append({"case": p["case"], "observed_extra_h": p["extra_h"], "modeled_extra_h": m,
                     "observed_cycle_h": p["cycle_h"], "modeled_cycle_h": p["cycle_h"] - (p["extra_h"] - m),
                     "repeats": p["repeats"]})
    obs = sum(r["observed_extra_h"] for r in rows)
    mod = sum(r["modeled_extra_h"] for r in rows)
    rng = random.Random(seed)  # bootstrap over cases: sampling uncertainty only, not model uncertainty
    reds = []
    for _ in range(n_boot if rows else 0):
        s = [rows[rng.randrange(len(rows))] for _ in rows]
        reds.append(sum(r["observed_extra_h"] - r["modeled_extra_h"] for r in s))
    reds.sort()
    lo, hi = (reds[int(0.025 * len(reds))], reds[int(0.975 * len(reds)) - 1]) if reds else (0.0, 0.0)
    focus = analysis["rework"]["activity"]
    n_aff = sum(1 for r in rows if r["repeats"])
    loop_edges = [e for e in analysis["edges"] if e["is_loop"] and e["source"] == focus]
    modeled_edges = {}
    if loop_edges and n_aff:  # the whole reduction is taken from the return transition's wait
        e = max(loop_edges, key=lambda x: x["total_wait_h"]["value"])
        new_total = max(0.0, e["total_wait_h"]["value"] - (obs - mod))
        modeled_edges[e["id"]] = {"mean_wait_h": est(new_total / e["count"]["value"], "hours", "observed total wait on the return transition minus the modelled reduction, per transition"),
                                  "total_wait_h": est(new_total, "case-hours", "observed − modelled reduction")}

    def five(xs):
        xs = sorted(xs)
        pick = lambda p: xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]  # noqa: E731
        return {"min": xs[0], "q1": pick(0.25), "median": pick(0.5), "q3": pick(0.75), "max": xs[-1], "n": len(xs)} if xs else None

    aff_rows = [r for r in rows if r["repeats"]]
    return {
        "modeled_edges": modeled_edges,
        "boxplot": {"unit": "hours", "scope": "affected cases, cycle time", "observed": five([r["observed_cycle_h"] for r in aff_rows]), "modeled": five([r["modeled_cycle_h"] for r in aff_rows]),
                    "all_observed": five([r["observed_cycle_h"] for r in rows]), "all_modeled": five([r["modeled_cycle_h"] for r in rows])},
        "policy": policy, "seed": seed, "bootstrap_replications": n_boot,
        "observed_extra_case_hours": analysis["rework"]["extra_case_hours"],
        "modeled_extra_case_hours": est(mod, "case-hours", "policy applied per affected case"),
        "modeled_reduction_case_hours": est(obs - mod, "case-hours", "observed - modeled"),
        "reduction_interval_95": est([lo, hi], "case-hours", f"case bootstrap, B={n_boot}, seed={seed}"),
        "mandatory_steps_kept": {s: True for s in required_steps},
        "events_removed": 0,
        "focus_activity_events_modeled": analysis["rework"]["activity_events"]["value"],
        "cases": rows,
        "assumptions": [
            f"The repeated '{focus}' still happens; only the wait inside the loop changes.",
            "Other steps keep their observed durations; no queue interaction is modelled here.",
            "The interval reflects which cases were sampled, not whether the policy would work.",
        ],
        "not_claimed": ["labour hours", "cost savings", "a causal effect"],
    }


def compare_followup(sim: dict, followup_analysis: dict) -> dict:
    """Projection versus a later observed period, per affected case so different volumes stay comparable."""
    n_aff = sum(1 for r in sim["cases"] if r["repeats"])
    proj = sim["modeled_extra_case_hours"]["value"] / n_aff if n_aff else 0.0
    fa = followup_analysis["rework"]
    obs = fa["extra_case_hours"]["value"] / fa["affected_cases"]["value"] if fa["affected_cases"]["value"] else 0.0
    return {
        "projected_extra_h_per_affected_case": est(proj, "hours", "simulation"),
        "observed_extra_h_per_affected_case": {"kind": "calculated", "value": obs, "unit": "hours", "source": "follow-up log"},
        "error_h": {"kind": "calculated", "value": obs - proj, "unit": "hours", "source": "observed - projected"},
        "abs_pct_error": {"kind": "calculated", "value": abs(obs - proj) / obs if obs else None, "unit": "ratio", "source": "|observed - projected| / observed"},
        "followup_affected_share": fa["affected_share"],
        "caveat": "A later period can differ for reasons unrelated to the change (volume, mix, staffing).",
    }


def queue_sim(arrivals_h: list[float], service_h: list[float], rework_prob: float, return_delay_h: list[float], servers: int,
              delay_factor: float, seed: int = 1, replications: int = 50) -> dict:
    """Separate stochastic view: an approval station with `servers` reviewers and a re-entry loop.

    Paired replications with common random numbers: each replication draws one set of service times,
    rework decisions and return delays, and runs baseline (factor 1.0) and intervention (delay_factor)
    on that same draw. Calibration against the real queue has not been validated; treat as a sketch.
    """
    import heapq

    if not arrivals_h or not service_h or servers < 1:
        return {"skipped": True, "reason": "not enough data for a queue model"}

    def one(rng: random.Random, factor: float) -> float:
        draws = [(rng.choice(service_h), rng.random() < rework_prob, rng.choice(return_delay_h) if return_delay_h else 0.0, rng.choice(service_h)) for _ in arrivals_h]
        jobs = [(t, i, 0) for i, t in enumerate(arrivals_h)]
        heapq.heapify(jobs)
        free = [0.0] * servers
        heapq.heapify(free)
        done_first: dict[int, float] = {}
        total = 0.0
        while jobs:
            t, i, k = heapq.heappop(jobs)
            start = max(t, heapq.heappop(free))
            end = start + (draws[i][0] if k == 0 else draws[i][3])
            heapq.heappush(free, end)
            if k == 0:
                done_first[i] = end
                if draws[i][1]:
                    heapq.heappush(jobs, (end + draws[i][2] * factor, i, 1))
            else:
                total += end - done_first[i]
        return total

    diffs, base, inter = [], [], []
    for r in range(replications):
        b = one(random.Random(seed * 100003 + r), 1.0)
        v = one(random.Random(seed * 100003 + r), delay_factor)
        base.append(b)
        inter.append(v)
        diffs.append(b - v)
    diffs.sort()
    n = len(diffs)
    mean = sum(diffs) / n
    return {"skipped": False, "servers": servers, "replications": replications, "seed": seed, "paired": True, "warm_up": "none: the observed arrival sequence is replayed from an empty system",
            "baseline_loop_case_hours": est(sum(base) / n, "case-hours", "queue model, mean over replications"),
            "intervention_loop_case_hours": est(sum(inter) / n, "case-hours", "queue model, mean over replications"),
            "reduction_case_hours": est(mean, "case-hours", "mean paired difference"),
            "reduction_interval_95": est([diffs[int(0.025 * n)], diffs[max(0, int(0.975 * n) - 1)]], "case-hours", "percentiles of paired differences"),
            "caveat": "Queue calibration is unvalidated: service times and return delays are resampled from the log, and reviewer count is an assumption."}
