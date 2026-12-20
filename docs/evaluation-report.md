# Evaluation report — 19 December 2026

Command: `python scripts/evaluate.py receipt.xes`. Raw results: `docs/verification/evaluation_raw.json`; log: `docs/verification/evaluation.log`. **No model provider was called; token use and cost are zero and say nothing about a model-driven run.** The earlier frequency-only benchmark is kept in `docs/benchmark-report.md`.

## How independent is the ground truth?
Seven process trees (sequence, choice, parallel, loop, optional, and two combined ones) are written by hand in the script. Traces are drawn by a sampler in the script, and "is this trace valid?" is answered by a language enumerator in the script. Neither shares code with the engine or with r4pm. Held-out traces are drawn with different seeds from the training logs. **But the same author wrote the product, the oracle and the scenarios in one session.** Treat this as a consistency check stronger than the first benchmark, not as an external evaluation.

## 1. Discovery (35 logs: 7 structures × 5 seeds; 150 training cases each, with 4 timestamp ties, 6 duplicate rows, 5 open cases)
| Measure | FLOWMIND (Inductive Miner via r4pm) | Simple baseline (accept if every directly-follows pair was seen) |
|---|---|---|
| Operator structure equals the true model | 35/35 | not applicable |
| Fresh valid traces accepted | 186/186 (100.0%) | 186/186 (100.0%) |
| Labelled invalid traces rejected | 1090/1090 (100.0%) | 1034/1090 (94.9%) |
| Completed-case variant count exact | 35/35 | 0/35 (raw rows, no duplicate or completion handling) |
| Rework case count exact | 35/35 | not measured |

Reading: the models are small and the logs are clean apart from the injected noise, so full marks are expected. The baseline accepts every valid trace too; the measured difference is 56 invalid traces it lets through. The number of distinct valid held-out traces is small (186 in total) because these languages are small.

## 2. Conformance against the true model (1276 labelled held-out traces)
- Conforming or deviating verdict correct: 1276/1276 (100.0%).
- Deviation **kind** correct (missing, unmodelled, out of order, repeated): 948/1090 (87.0%). The misses are real: an optimal alignment can explain a swap as a missing step plus an extra one, and a repeat inside a loop as an order problem.

## 3. Recommendation accuracy (40 planted scenarios: loop, slow ordinary step, slow cohort with a negligible loop, nothing; 10 seeds each)
| Method | Right action (change the loop or not) | Right cause named | Both right, by scenario |
|---|---|---|---|
| Deterministic 7-step run (proposes a loop change whenever a loop exists) | 30/40 | 20/40 | loop 10/10, none 10/10, slow_step 0/10, cohort 0/10 |
| Simple baseline (rework share above 10%) | 40/40 | 20/40 | loop 10/10, none 10/10, slow_step 0/10, cohort 0/10 |
| Adaptive investigation, offline rule planner | 40/40 | 39/40 | loop 10/10, none 9/10, slow_step 10/10, cohort 10/10 |

Reading: **the simple baseline gets the action right as often as the investigation does.** The investigation's measured advantage is naming a cause other than the loop, and not recommending a change on a two-case loop. The scenarios and the planner's thresholds were designed by the same author, so this is partly circular. One "nothing planted" case was mislabelled by the investigation (a hypothesis came out supported by chance). Investigation time: median 7.6 ms, 8–12 steps, 0 model calls.

## 4. Simulation error (20 seeds; log-normal loop waits; true effect drawn from 20–80%; assumption fixed at 50% beforehand)
Mean absolute error of projected versus later-observed extra hours per affected case: **24.0%** (no-change forecast: 93.9%). This measures how far a fixed 50% assumption is from a random true effect. It is not evidence about real projection accuracy.

## 5. Public event log
"Receipt phase of an environmental permit application process (WABO), CoSeLoG project", doi:10.4121/12709127.v2, listed at 4TU.ResearchData under "4TU General Terms of Use". The file was fetched for this run and is **not included in the repository**; the terms were not read in full.

- Imported through the ordinary XES path: 8577 events, 1434 cases, 0 rows rejected, 0 cases quarantined, 0.3 s.
- **606 of 1434 cases were classed incomplete** because FLOWMIND assumed the single most common last step ("T10 Determine necessity to stop indication") is the end. This log has several legitimate end steps. That is a real weakness of the one-end-step default, not a property of the data.
- 33 variants among the 828 completed cases. Half used for discovery, half held out:

| Noise threshold | Operators found | Held-out cases fitting exactly | Held-out log fitness | Held-out precision |
|---|---|---|---|---|
| 0.0 | {'seq': 5, 'and': 3, 'loop': 4, 'opt': 7, 'xor': 1} | 404/414 | 0.992 | 0.546 |
| 0.2 | {'seq': 3, 'loop': 2, 'opt': 5, 'xor': 1} | 352/414 | 0.967 | 0.828 |
| 0.5 | {'seq': 4, 'loop': 2, 'xor': 2, 'opt': 3} | 352/414 | 0.967 | 0.814 |

- Directly-follows baseline on the same held-out half: 403/414 accepted. **Discovery shows no fitness advantage over the baseline here**; baseline precision was not measured.
- Investigation on this log (64 ms): rework affects 0.6% of cases, so the loop explanation was refuted; it reported "investigate other cause" and asked for more evidence (2 requests, the first being the excluded share). No ground truth exists for this log, so this is an observation, not an accuracy figure.

## Not measured
Model-planner behaviour and its token cost; larger logs; runtime under load; object-centric data; any competitor. No causal or financial claim is made anywhere in this report.

## Unsupported process structures
Duplicate activity labels with different meaning, inclusive choice, interleaving, data-dependent conditions, time and resource rules, object-centric processes, more than one end step without configuration, and models in which one activity appears twice.
