"""Synthetic order-log generator. Produces CSV text only; analysis always goes through the same
import and mining services as customer data. Nothing here computes a result."""
from __future__ import annotations

import csv
import io
import random
from datetime import datetime, timedelta

ACTIVITIES = ["Receive order", "Verify", "Approve", "Fulfill", "Close"]
REGIONS = ["North", "South", "East", "West"]


def generate_orders_csv(
    seed: int = 20261219,
    n_orders: int = 100,
    n_rework: int = 20,
    extra_hours: float = 48.0,
    start: str = "2026-09-01T08:00:00",
    tz: str = "Asia/Kolkata",
    prefix: str = "ORD",
    incomplete: int = 0,
) -> str:
    """n_orders completed orders; exactly n_rework repeat approval once, extra_hours after the first.

    `incomplete` adds open orders (no Close) so incomplete-case handling can be exercised.
    """
    if not 0 <= n_rework <= n_orders:
        raise ValueError("n_rework must be between 0 and n_orders")
    rng = random.Random(seed)
    # Rework is deliberately more common in one region so the cohort-mix check has something to find.
    weights = []
    meta = []
    for _ in range(n_orders):
        region = rng.choice(REGIONS)
        priority = "express" if rng.random() < 0.25 else "standard"
        meta.append((region, priority))
        weights.append(3.0 if region == "West" else 1.0)
    idx = list(range(n_orders))
    rework: set[int] = set()
    while len(rework) < n_rework:
        rework.add(rng.choices(idx, weights=weights)[0])
    t0 = datetime.fromisoformat(start)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["order_id", "step", "status", "event_time", "timezone", "handled_by", "region", "priority"])

    def row(oid, act, t, who, region, priority):
        w.writerow([oid, act, "complete", t.strftime("%Y-%m-%dT%H:%M:%S"), tz, who, region, priority])

    for i in range(n_orders + incomplete):
        oid = f"{prefix}-{i + 1:04d}"
        region, priority = meta[i] if i < n_orders else (rng.choice(REGIONS), "standard")
        t = t0 + timedelta(hours=3 * i, minutes=rng.randrange(0, 50))
        clerk = f"clerk{rng.randrange(1, 5)}"
        approver = f"approver{rng.randrange(1, 4)}"
        row(oid, "Receive order", t, clerk, region, priority)
        t += timedelta(minutes=rng.randrange(20, 90))
        row(oid, "Verify", t, clerk, region, priority)
        t += timedelta(minutes=rng.randrange(120, 300))
        first_approve = t
        row(oid, "Approve", t, approver, region, priority)
        if i >= n_orders:
            continue  # open order: stops after first approval
        if i in rework:
            back = first_approve + timedelta(hours=extra_hours) - timedelta(minutes=rng.randrange(60, 240))
            row(oid, "Verify", back, clerk, region, priority)
            t = first_approve + timedelta(hours=extra_hours)
            row(oid, "Approve", t, approver, region, priority)
        t += timedelta(minutes=rng.randrange(180, 420))
        row(oid, "Fulfill", t, f"warehouse{rng.randrange(1, 3)}", region, priority)
        t += timedelta(minutes=rng.randrange(60, 180))
        row(oid, "Close", t, clerk, region, priority)
    return out.getvalue()


DEMO_MAPPING = {
    "case": "order_id",
    "activity": "step",
    "timestamp": "event_time",
    "lifecycle": "status",
    "timezone_column": "timezone",
    "default_timezone": "UTC",
    "resource": "handled_by",
    "event_id": None,
    "sequence": None,
    "lifecycle_map": {"complete": "complete", "start": "start"},
    "end_activities": ["Close"],
    "attributes": ["region", "priority"],
}

DEMO_MODEL = {
    "steps": [
        {"activity": "Receive order", "required": True},
        {"activity": "Verify", "required": True},
        {"activity": "Approve", "required": True},
        {"activity": "Fulfill", "required": True},
        {"activity": "Close", "required": True},
    ],
    "end_activities": ["Close"],
}
