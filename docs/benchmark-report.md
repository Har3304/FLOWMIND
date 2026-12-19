# Benchmark report — synthetic only

Command: `python scripts/benchmark.py` at commit 0102df6. Raw results: `docs/verification/benchmark_raw.json`. 30 generated logs, seeds 1–30; each has 120 completed orders, 5–40 rework cases, 0–10 open orders and 0–12 exact duplicate rows, rows shuffled. Baseline: a frequency-only report (counts on raw rows; no duplicate handling, no completion rule, no durations). Both methods read identical rows. No live model call and no replayed response is involved.

| Metric | FLOWMIND | Frequency-only | Unit |
|---|---|---|---|
| Variant count accuracy | 30/30 (100.0%) | 0/30 (0.0%) | logs with the exact number of completed-case variants |
| Rework recall | 650/650 (100.0%) | 650/650 (100.0%) | true rework cases found |
| Rework precision | 650/650 (100.0%) | 650/684 (95.0%) | flagged cases that are true rework |
| Case coverage | 3769/3769 (100.0%) | 3600/3769 (95.5%) | cases put in the right bucket (completed or not) |
| Holdout absolute % error | mean 24.2%, median 21.9%, max 64.2% (n=30) | mean 119.6%, median 109.5%, max 228.3% (n=30) | projected versus later-observed extra hours per affected case |

## How to read this
- **The perfect scores are close to tautological.** The generator and the pipeline were written by the same author, and the injected noise (exact duplicates, open orders) is exactly what the pipeline handles. They show the handling works on that noise; they say nothing about messy real logs.
- **Rework recall is a tie** (no advantage). The baseline's lower precision comes only from duplicated approval rows.
- **The holdout error is the assumption error.** Each later period removed a random 30–70% of the wait while the simulation assumed 50%, so the error is |0.5 − true share| ÷ (1 − true share) by construction. The baseline "no change" forecast is a deliberately naive comparator. This is **inconclusive** about real projection accuracy.
- Regressions: none observed. Not measured: runtime, memory, larger logs, real data.

These results do not support any client-benefit claim beyond "duplicates and open cases are handled, and projections are recorded against later observations".
