# FLOWMIND — process change laboratory (interim build)

Decide whether shortening an approval rework loop is worth trying: see how many orders loop, how much elapsed case time the loop adds, and what a stated assumption would change — with observed numbers kept apart from estimates.

**State: incomplete.** Only the offline analysis core and its tests exist. See `STATUS.md` before relying on anything.

```
cd backend && pip install -e ".[dev]" && python -m flowmind.cli demo
python -m flowmind.cli analyze your_log.csv --out result.json
```

Fixture result (synthetic, seed 20261219, run on Linux): 100 completed orders, 20 affected (20%), 120 approval events, 960 extra case-hours calculated; halving the loop wait models a 480 case-hour reduction (estimate). Case-hours are elapsed time, not labour cost or savings.

PM4Py is AGPL-3.0. Specification: `docs/reference/`.
