# COMPLETION REPORT — FLOWMIND

Dated 19 December 2026. Code verified at commit `0102df6`; this report and the documents were committed afterwards. **Self-audited: the same session built and checked the work. No independent reviewer was involved.**

## 1. Executive verdict

**Demo-ready** for an offline demonstration on synthetic data, on Linux. **Not a pilot candidate. Not complete.**

What works end to end, verified through the real API and a real browser: public demo entry → import through the ordinary pipeline → seven-step run → process map → loop drilldown to anonymised traces → conformance → editable assumption → live re-run → projection versus a later period → approval-controlled proposal → downloadable brief. Modes supported: offline (verified), assisted and bounded automation (verified with a mocked provider only).

Top three unresolved risks:
1. **Security is prototype-grade.** Bearer tokens with no expiry, no SSO or MFA, no rate limit on the public demo endpoint, no penetration test.
2. **Large parts of the delivery were never executed:** Windows, the Docker image, the CI workflow, PostgreSQL, and every live model provider.
3. **Analytical scope is narrow and the evidence is synthetic.** Conformance handles only a sequence of required/optional steps; model discovery was lost with PM4Py; the benchmark is partly tautological; no real log and no competitor has been tested.

## 2. Scope and completion

Register: `docs/REQUIREMENTS_MATRIX.md` and `docs/requirements.json`, 90 requirements. **It was written after implementation, not frozen before it, which the brief required (R-120, recorded as failed).** One item is enumerated as not applicable (R-091, OMNI adapter: no such runtime exists here) and is outside the denominator.

| Level | N | Implemented I | Implementation coverage I/N | Verified V | Verified coverage V/N | Partial | Missing | Failed | Blocked | Not run |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 90 | 79 | 79/90 = 87.7778% | 74 | 74/90 = 82.2222% | 8 | 3 | 1 | 3 | 7 |
| critical | 21 | 21 | 21/21 = 100.0000% | 21 | 21/21 = 100.0000% | 0 | 0 | 0 | 0 | 0 |
| core | 64 | 56 | 56/64 = 87.5000% | 52 | 52/64 = 81.2500% | 5 | 3 | 1 | 2 | 6 |
| enhancement | 5 | 2 | 2/5 = 40.0000% | 1 | 1/5 = 20.0000% | 3 | 0 | 0 | 1 | 1 |

"Implemented" counts only fully implemented items. "Verified" means fully implemented and its check passed. These are counts of requirements, not measures of code quality or accuracy. Several "pass" rows carry a stated limitation (for example a control present but not clicked by a test); read the Limitation column.

**Change against the original brief:** it specified PM4Py. On 19 December the owner instructed its removal for licensing reasons. R-026 is met with an in-house scan; R-027 (process-model discovery) is now missing.

## 3. Functional inventory

| Area | State | Code | Evidence |
|---|---|---|---|
| CSV / XES / read-only SQLite import, mapping preview, reject reasons, duplicates, tie quarantine, corrections, revert | Working | `backend/flowmind/ingest.py`, `service.py` | `test_acceptance.py`, `test_api.py` |
| Discovery: graph, variants, waits, rework, cohort mix | Working | `engine.py` | acceptance tests; independent recount on every run |
| Conformance by optimal alignment, explained deviations | Working for sequence models | `engine.align`, `engine.conformance` | hand-prepared expectations; r4pm cross-check agrees |
| Policy simulation with bootstrap interval | Working | `sim.simulate_policy` | 480 / 240 / 720 cases |
| Queue simulation, paired replications | Working, **unvalidated calibration** | `sim.queue_sim` | unit test only |
| Projection versus observation, persisted | Working | `sim.compare_followup`, `ProjectionRecord` | API + browser |
| Approvals bound to input hash, expiry, separation of duties, undo | Working | `service.py` | API + browser |
| Runs: 7 roles, checkpoints, resume, cancel, step-through, event stream | Working | `runs.py`, `api.py` | API + browser (background-thread path exercised by the browser tests) |
| Provider adapter (Hugging Face, Groq, Ollama, replay, offline) | **Mocked only** | `llm.py` | mock transport tests |
| Web app: 7 sections, Ask panel, presenter view, appearance studio | Working | `frontend/src` | 9 browser tests, 34 screenshots |
| Exports: HTML brief, CSV, JSON | Working | `present.py` | API + browser download |

Placeholders, stubs and gaps you should know about:
- Agent "roles" are deterministic functions with declared tools and stop conditions. Tool permissions are **declared, not enforced**. There is no autonomous planning.
- The Ask panel answers a **fixed set of questions** from stored evidence; no free-text questions.
- Start/complete lifecycle events are stored, but waits are computed between completions only.
- The demo's reviewed model is loaded with the sample and logged as such; it is not a real review.
- `docs/providers.md` describes endpoints taken from research, not from calls made here.
- No TODO markers or disabled routes remain in the source.

## 4. Test and build evidence

Baseline: none existed at the start (empty directory). First interim checkpoint: 17 acceptance tests; second: 19. One of those 19 (`test_builtin_miner_matches_pm4py`) was **removed** when PM4Py was removed, because it compared against a library that is no longer installed; it was replaced by `test_alignment_against_hand_prepared_expectations` and `test_no_pm4py_dependency`. The other 18 still pass unchanged apart from one added assertion.

Final run (Linux 6.x, Python 3.13.18, Node 22.23.5, Chrome for Testing 158), logs in `docs/verification/`:

| Command | Result | Exit | Log |
|---|---|---|---|
| `ruff check flowmind tests` | clean | 0 | `ruff.log` |
| `npx tsc --noEmit` | clean | 0 | `frontend_typecheck.log` |
| `npx vitest run` | 98 passed, 0 failed, 0 skipped | 0 | `frontend_unit.log` |
| `npm run build` | built | 0 | `frontend_build.log` |
| `python -m pytest -v` (backend + browser) | **51 collected: 51 passed, 0 failed, 0 skipped, 0 xfailed, 0 errors** | 0 | `pytest_full.log` |
| critical tests repeated | 24 passed | 0 | `pytest_critical_repeat.log` |
| fresh virtualenv, no credentials, no r4pm, no browser | 42 passed | 0 | `clean_install_no_credentials.log` |
| `python -m flowmind.cli demo` | 960 / 480, 3 checks pass | 0 | `cli_demo.log` |
| `python scripts/benchmark.py` | completed | 0 | `benchmark.log`, `benchmark_raw.json` |

Failures found during the build and fixed (assertions were not weakened; where a test expectation was wrong it is noted):
- Default loop activity picked "Verify" instead of "Approve" (488.8 instead of 480). Engine rule fixed.
- Content hash depended on source row order for tied events. Fixed.
- Forward edge Verify→Approve was marked as a loop. Engine rule fixed.
- Status colours fell below 4.5:1 on tinted rows in several themes. Token derivation fixed.
- Presenter toggle crashed the trace panel; presenter labels could not be resolved to cases. Fixed.
- Horizontal overflow at 390 px from the navigation and from hidden labels in tables. Fixed.
- A test required the optional r4pm library; found by the clean install. Test fixed.
- Wrong test expectations corrected: a time-zone hour, an error message, a paused-run page, two selectors.

Platforms: **Linux: verified. Windows 11: not run. macOS: not run.** Docker: the daemon was unavailable, so the image was never built.

## 5. AI / provider report

| Provider | Configured here | Live-verified | Mocked | Notes |
|---|---|---|---|---|
| Offline (default) | yes | yes — zero requests | — | all analysis runs this way |
| Hugging Face | no | **no** | yes | request shape, auth header, usage parsing, retries, cooldown, ceilings |
| Groq | no | **no** | no | shares the OpenAI-style code path; not exercised |
| Ollama | no | **no** | no | separate request shape; not exercised |
| Replay | — | yes (file-based) | — | labelled `replay` in results |

Live requests made: 0. Tokens: 0. Measured cost: 0. No key was supplied, so live behaviour is **untested**. Deterministic: all mining, conformance, simulation, validation, Ask answers and proposals. Model-dependent: one optional explanation of at most 80 words per run, rejected if it states a number absent from the evidence. Failure of the provider does not fail the run (tested with a mock).

## 6. Differentiator evaluation

Six workflow differences from the competitor research are built and tested on FLOWMIND alone (`docs/competition.md` §4). **None has been compared with a competitor, so no superiority is claimed.** Fixture expectations are specification literals plus a csv-module recount in the test file. Synthetic benchmark (30 logs, seeds 1–30; `docs/benchmark-report.md`): variant count exact on 30/30 versus 0/30 for a frequency-only report; rework recall 650/650 for both; case coverage 3769/3769 versus 3600/3769; holdout error mean 24.2% versus 119.6%. The perfect scores are partly tautological and the holdout error is the assumption error by construction. **These results do not support a client-benefit claim.** No ROI figure exists.

## 7. UI and UX audit

| Screen | Reference | Built | Departures |
|---|---|---|---|
| Decision lab | Image 2 | assumption editor, five labelled figures, matched histograms, confounders, projection check, proposals | no before/after map comparison, no box plot, no per-case table, no cohort selector |
| Process map | Image 1 | graph with width by count, dashed loop, delay shading, variants, anonymised trace with timeline, sortable transitions | no Start/End nodes, no zoom, no narrative "why waiting" card |
| Conformance | Image 3 | reviewed model, aligned paths with marks, alignment explanation, deviations with human findings | no date filter, no trend deltas; data-quality flags live on Import |
| Import, Saved runs, Evidence & review, Settings | none | built | own design |
| Appearance studio | Image 3 | six presets, light/dark/system, contrast, density, motion, text size, custom accent, preview/undo/reset, JSON import/export | drawer over the page rather than a fixed column |

Navigation labels, brand mark and layout are original. Animation comes only from stored run events and CSS state transitions.

Theme matrix, measured in the browser on the Process map page at 1440 px (DOM audit of text against its background):

| Variant | Worst contrast | Text nodes checked | Below 4.5 | Overlaps | Horizontal overflow px |
|---|---|---|---|---|---|
| Neural Nexus / Light | 4.6 | 118 | 0 | 0 | 0 |
| Neural Nexus / Dark | 5.32 | 118 | 0 | 0 | 0 |
| Porcelain / Light | 4.66 | 118 | 0 | 0 | 0 |
| Porcelain / Dark | 4.75 | 118 | 0 | 0 | 0 |
| Blueprint / Light | 4.61 | 118 | 0 | 0 | 0 |
| Blueprint / Dark | 4.52 | 118 | 0 | 0 | 0 |
| Copper Atelier / Light | 4.56 | 118 | 0 | 0 | 0 |
| Copper Atelier / Dark | 5.04 | 118 | 0 | 0 | 0 |
| Orchid / Light | 4.62 | 118 | 0 | 0 | 0 |
| Orchid / Dark | 4.79 | 118 | 0 | 0 | 0 |
| Field Notes / Light | 4.56 | 118 | 0 | 0 | 0 |
| Field Notes / Dark | 4.71 | 118 | 0 | 0 | 0 |

Token-level contrast is also asserted for 96 combinations (6 presets × light/dark × standard/high × 4 accents). Screenshots: `docs/verification/screenshots/` (34 files: six pages at 390, 768 and 1440; twelve theme variants; run monitor; approval; follow-up; empty workspace).

Known visual defects: a selected loop edge is drawn very heavy in dark themes; histogram labels are small at 390 px; the map's loop label can touch the curve; toasts can cover table rows briefly; theme-specific touches (grid, contour, halo) are subtle. Not tested: screen readers, Firefox, Safari, print.

## 8. Operational and security readiness

Tenant isolation, role checks, presenter redaction, approval binding, idempotency, resume from checkpoints, upload limits and log redaction are implemented and tested (`docs/threat-model.md` lists controls and residual risks). Schema: one Alembic migration, applied at startup; downgrade never run. **Deployment was not assessed**: no TLS, backups, CVE scan, load test or container build. Installation was verified only as a clean virtualenv on Linux.

## 9. Known gaps and remediation

**Critical for any pilot**
1. Authentication and abuse controls — `api.py current_user`, `demo_session`. Add token expiry and rotation, rate limiting, optional SSO. Check: expired token returns 401; 30 demo requests a minute returns 429.
2. Unexecuted delivery — `Dockerfile`, `scripts/setup.ps1`, `.github/workflows/ci.yml`. Run each; check: `docker compose up` serves `/api/health`; the 51 tests pass on Windows.
3. Live provider — `llm.py`. One bounded Hugging Face call with a supplied key; record model, tokens, latency.
4. Independent audit in a fresh session, using the kit's audit prompt.

**Major**
5. Conformance model class and model discovery — `engine.conformance`. Integrate r4pm for Petri-net alignments and inductive mining; check against the same hand-prepared cases plus loop and choice models.
6. PostgreSQL — never run. Check: the API suite passes with a PostgreSQL URL.
7. Real data — no real log has been loaded. Run the pilot plan.
8. Enforce role tool permissions and add output schemas per step — `runs.py`.
9. Start/complete lifecycle not used for waiting versus working time — `engine.analyze`.

**Minor**
10. Reference-image gaps listed in §7; visual defects listed in §7.
11. Brief export ignores the active theme — `present.brief_html`.
12. Loading, stale and retry states have no automated check.
13. Cancellation takes effect between steps only.

Effort is not estimated: there is no grounded basis for a range.

## 10. Reproduction and handover

Setup, run, test, demo, reset and export commands: `STATUS.md` and `README.md`. Matrix: `docs/REQUIREMENTS_MATRIX.md`. Logs and raw results: `docs/verification/`. Licence audit: `docs/licensing.md`, `sbom.cdx.json`. **FLOWMIND itself has no licence; the owner has not chosen one.**

Continuation prompt for the first unverified item: "In the FLOWMIND repository run `docker compose up --build` and, on Windows 11, `scripts/setup.ps1`; save the output under docs/verification/, fix failures without weakening tests, and update R-082 and R-101."
