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
    return {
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
