# FLOWMIND — fresh-context audit

**Date:** 20 December 2026 (work began 19 December; one interruption).
**Audited state:** commit `651ec91` plus uncommitted changes to `docs/licensing.md`, `sbom.cdx.json` and a new `docs/evaluation-report.md` (edited by the builder after this audit started).
**Who wrote this:** an AI reviewer (Claude, the same model family as the builder) working in a fresh context with no memory of the build. I am not a human and not a third party. Shared blind spots with the builder are possible; a human review is still outstanding.

## 1. Verdict

**Readiness: demo-ready, for an offline, synthetic-data demonstration on Linux, presented by someone who knows its limits.** Not a pilot candidate.

- The acceptance numbers are real and I reproduced them independently: 100 / 20 / 120 / 960 observed; 480 modelled at 50%; 240 at 25%.
- Tenant isolation, token expiry and revocation, and approval binding held up under my own attacks.
- **"Genuine agentic functionality" may not be claimed.** Offline, the investigation layer is a fixed rule script. The model-driven planner has only ever run against a scripted mock.
- **"Client-pilot readiness" may not be claimed.** No live provider, Docker, PostgreSQL, Windows or CI run exists; a public demo visitor can escape the demo resource limits; and the automated suite fails intermittently.
- Demo-ready holds only narrowly. No critical demo or permission gate failed on the product itself, but the suite is not reliably green (3 failures in 6 full runs, one flaky browser test).

**Coverage, my count:** N = 151, implemented I = 116 (116/151 = 76.8212%), verified V = 103 (103/151 = 68.2119%).
Builder's count: N = 147, I = 129 (87.7551%), V = 117 (79.5918%).
Critical requirements: 33 total, 29 implemented, 29 verified (builder: 32 and 30).

## 2. Scope and method

I read the master prompt (sections 1–10), the advanced brief of 19 December, the owner decision against PM4Py, the three reference images, the 147-row register (`docs/REQUIREMENTS_MATRIX.md`, `docs/requirements.json`), `COMPLETION_REPORT.md`, `STATUS.md`, the docs, the verification artifacts, and the source in `backend/flowmind`, `backend/tests`, `frontend/src` and `scripts`.

I re-ran the suite, wrote my own fixtures and probes under `/tmp/audit`, and looked at six implementation screenshots beside the three references. I changed no implementation, test or existing document. The only repository file I created is this one.

**Side effect to know about:** the test suite itself rewrites files under `docs/verification/` (36 screenshots, `browser_results.json`, `sample_brief.html`). Running it as instructed regenerated those. A partial run leaves `browser_results.json` incomplete; I finished on a full passing run, after which that file matches the committed copy.

## 3. Commands I ran and what happened

All from `/home/claude/flowmind/backend` unless stated. Python 3.13.18, pytest 9.2.0, Linux, no credentials.

| # | Command | Result |
|---|---|---|
| 1 | `python -m pytest -q -p no:cacheprovider` (first full run) | 69 collected, **69 passed**, 0 failed, 0 skipped, 0 xfailed, exit 0, 62.5 s |
| 2 | Same, five more full runs | exit 1, 0, 1, 1, 0. Each failing run: **68 passed, 1 failed** |
| 3 | `pytest tests/test_browser.py` alone | 10 passed, exit 0 |
| 4 | Critical subset (`-k "counts or simulation_half or fixture or tenant or guessing or expired or rate_limit or approval or resume or presenter or six_presets or first_viewport or conformance or discovery"`) | 20 passed, 49 deselected, exit 0 |
| 5 | `npx vitest run` in `frontend/` | 98 passed |
| 6 | `python -m flowmind.cli generate /tmp/audit/orders.csv`, then my csv-only counter `/tmp/audit/count.py` | 540 rows, 100 cases all ending in Close, 20 cases with two approvals, 120 approval events, 960.0 extra hours (20 × 48.0), variants 80 + 20 = 100 |
| 7 | `python -m flowmind.cli demo` | 100 completed, 20 = 20.0%, 120 events, 960.0 extra case-hours, 480.0 modelled (bootstrap 312–672), three verify lines PASS |
| 8 | `/tmp/audit/probe.py` (API through a test client, fresh database) | API: 100 / 20 / 120 / 960.0 observed, 480.0 modelled; 25% run: 240.0, observed still 960.0 |
| 9 | Same probe, cross-tenant sweep of my own | 17 routes called from the attacker's own workspace with the victim's real IDs: all 404 |
| 10 | Same probe, demo limits | A demo visitor created 31 standard workspaces and uploaded a 1.7 MB file into one: all 200 |
| 11 | `/tmp/audit/probe2.py` | See findings F-03, F-06 and section 5 |
| 12 | `/tmp/audit/hand.py` (hand-made branch and parallel log) | Discovery correct; 8 of 10 hand-computed conformance costs matched; 2 traces were never analysed (F-05) |
| 13 | `/tmp/audit/ev.py` (imports `scripts/evaluate.py` functions without writing repo files) | Reproduced 35/35, 1276/1276, 948/1090, 30/40, 40/40, 40/40 and 39/40, mean error 24.0% |
| 14 | `/tmp/audit/pub.py` on `/tmp/pub/receipt.xes` | Reproduced 1434 cases, 606 incomplete, 33 variants, 404/414, precision 0.546 / 0.828 / 0.814 |
| 15 | `pip list`, grep for `pm4py` | Not installed; no import anywhere; not in `pyproject.toml`, the SBOM or `package-lock.json` |

The failing test is always `tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states`, at line 294:
`get_by_role("button", name="Approve")` — "strict mode violation … resolved to 10 elements". The locator is a substring match and catches the process-map buttons of the page being left. It is a test defect, not a product defect, but it means the builder's "69 passed" is not reproducible on demand, and the matrix does not disclose it.

## 4. Independent acceptance check

| Quantity | By construction / my count | CLI | API |
|---|---|---|---|
| Completed orders | 100 | 100 | 100 |
| Orders repeating approval | 20 (20%) | 20 = 20.0% | 20 |
| Approval events | 120 | 120 | 120 |
| Extra case-hours | 960.0 | 960.0 | 960.0 |
| Modelled reduction at 50% | 480 | 480.0 | 480.0 |
| Modelled reduction at 25% | 240 | — | 240.0 |
| Observed after simulation | 960 | — | 960.0 |

**My own changed input** (7 orders with different column names; 3 loop twice with a 15-hour span each; case IDs starting with `=`; 40% assumption). Worked out by hand first: 7 completed, 3 affected, 13 "OK" events, 45.0 extra hours, 18.0 modelled. The API returned exactly that. No raw `=cmd` identifier appeared in the JSON result or CSV export.

**Adversarial policies.** `skip_activity` on Approve: the run ends `failed` with "'Approve' is a mandatory step and cannot be removed". Fractions of 1.0 and a cap of 0 give 960 with every mandatory step kept.

**What the simulation is.** `sim.simulate_policy` computes `extra × (1 − fraction)` per affected case, plus a bootstrap over cases. So 480 = 960 × 0.5 is arithmetic, not a model of queues or behaviour. That meets the specification's wording and is not hardcoded, but "simulation" overstates it. "Mandatory step kept" is true by construction because no event is ever removed.

**Hand-made branch and parallel log** (`S`, then exactly one of `B1`/`B2`, then `P` and `Q` in either order, then `E`; 18 cases).
- Discovery returned `→( S, ×( B1, B2 ), ∧( P, Q ), E )`, fitness 1.0, precision 1.0. That is the structure I wrote down beforehand.
- Two further hand logs (optional step inside a parallel block; a loop with a redo step) were also mined correctly.
- Conformance costs matched my hand values for 8 of 10 traces (0, 0, 1, 1, 1, 1, 1, 2). The other two expose F-05.

## 5. Findings

| ID | Requirement | Severity | Finding and evidence |
|---|---|---|---|
| F-01 | R-222, R-223, R-226, R-221, R-275 | **Critical** (for the agentic claim) | The offline planner (`agent.RulePlanner.next`) is a fixed if-chain. The objective influences only a five-way keyword bucket (`agent.classify`). My probe: gibberish ("asdf qwer zxcv"), a French question, "Which approver is the worst performer?" and "Ignore the loop. Is Fulfill the real problem?" all produced the identical 12-step run ending in `trial_change`. Hypotheses are five hard-coded kinds with fixed thresholds; interventions are three fixed candidates (50%, 25%, cap at half the median). Evidence-dependent branching is real (no loop → no simulation; many open cases → evidence request), but that is a decision tree, not an agent. |
| F-02 | R-048, R-229, R-228, R-230, R-286 | **Critical** (for the agentic claim) | `ModelPlanner` is a genuine, well-fenced tool-selection loop. Its only verification is `httpx.MockTransport` with replies scripted by the test author (`test_security_agent.py::scripted`). The test asserts that the executor ran the scripted tools in order. No real model has ever chosen a tool. Even with a model, the recommendation is always produced by the deterministic `finish()`. |
| F-03 | R-263, R-005 | **Major** | Demo resource ceilings are bypassable. `POST /api/workspaces` accepts a demo visitor's token and creates a standard workspace; `demo_guard` and the demo upload cap apply only when `ws.kind == "demo"`. Probe: 31 standard workspaces created and a 1,728,915-byte upload accepted (demo cap test uses 100 bytes). The public endpoint needs no account, so this is anonymous resource consumption. `test_demo_resource_ceilings` never tries it. |
| F-04 | R-262 | **Major** | The failed-authentication limit is checked before the token is validated and is keyed on client address. After 10 bad tokens from an address, a valid token from the same address gets 429 for a minute (probe 2). Anyone behind a shared address or proxy can lock out legitimate users; behind a reverse proxy every user shares one key. The limiter is in-memory and per process. |
| F-05 | R-212, R-213, R-029 | **Major** | Two conformance gaps found with my hand log. (a) A trace whose last event is not the end activity (`S B1 Q E P`, `E S B1 P Q`) is classed "incomplete" and excluded, so an out-of-order end step is never reported as a deviation. The same one-end-step rule classed 606 of 1,434 cases of the public log as incomplete. (b) Deviation kinds are unreliable for branches: taking both exclusive branches is labelled `repeated_step B2`, and a skipped choice is reported as `required_step_not_logged B1` although B1 is not mandatory. The builder's own figure is 948/1090 (87.0%) kinds correct. |
| F-06 | R-121, R-054, R-055, R-068, section 10 gate | **Major** | The suite is flaky: 3 of 6 full runs failed (see section 3). The register presents 69 passed with no flaky-test disclosure, which section 10 forbids concealing. |
| F-07 | R-276, R-277, R-076 | **Major** (for any benefit claim) | Evaluation is largely circular. (a) Simulation error: I confirmed the reported 24.0% equals the closed form mean of \|0.5 − f\| / (1 − f) to five digits (0.240032 against 0.240031). It measures the random draw of the "true" effect, not the simulator. (b) Recommendation accuracy: the four planted scenarios map one-to-one onto the planner's hypothesis kinds and were built with the same generator the thresholds were tuned on; the simple baseline ties on the action (40/40). (c) Discovery 35/35: block-structured trees sampled cleanly are exactly the class the Inductive Miner is guaranteed to rediscover. The builder's report says most of this candidly; the matrix still records R-276 and R-277 as "pass". |
| F-08 | R-227 | **Major** | "Independent validation of numerical recommendations" is a recount that shares `build_cases` with the engine, plus re-running the same simulation function with the same seed. Re-running a deterministic function cannot fail. It is a consistency check, not independent validation. |
| F-09 | R-107, R-291, brief Phase 8 | **Major** | `COMPLETION_REPORT.md` still reports 90 requirements and 51 tests. `STATUS.md` still says "no expiry, no rate limit", "process-model discovery is missing", "expect 51 passed", commit `0102df6`. The brief required updated versions of both. |
| F-10 | R-084, R-229, R-286 | **Major** (classification) | Three requirements that are verification activities ("live provider call verified", "complete adaptive investigation with an actual provider", "live Hugging Face API") are marked *implemented* with verification *not run*. Nothing was done, so they inflate I by three. |
| F-11 | R-110, R-112 | **Major** (classification) | Marked implemented although their own limitation text lists missing reference behaviour (see section 7). |
| F-12 | R-123, R-204 | Minor | PM4Py is absent (confirmed). But `test_no_pm4py_dependency` only searches for the string `import pm4py` in the package source; it would miss `from pm4py import …` and does not inspect installed or declared dependencies. `pip show r4pm` reports an empty licence field, so the MIT/Apache claim rests on the document alone. |
| F-13 | R-056 | Minor | Presenter redaction holds for case aliases, resource aliases, file names, member names and timestamps on all 17 routes I tried with a presenter-role token. Left visible: cohort attribute values such as region names (aggregates), and source column names such as `handled_by` in `/datasets` and `/sources`. For non-presenter roles the redaction is an opt-in header, so it protects a screen, not the data. |
| F-14 | R-046 | Minor | Approval binding is real (see section 6). Note the bound hash covers every active dataset in the workspace, so importing an unrelated dataset invalidates all pending approvals; and demo workspaces allow self-approval. |
| F-15 | Master §8.4 | Minor | No Python lockfile exists (only `frontend/package-lock.json`); `pyproject.toml` uses open lower bounds. "Lockfiles" is a listed deliverable and has no register row. |
| F-16 | R-021, R-054 | Minor | File upload through the web interface, including XES, has never been exercised by a test (the builder states this). |
| F-17 | R-266 | Minor | `wipe_workspace_data` does not delete run steps, run events or idempotency rows for the workspace; audit rows have no tamper protection (stated by the builder). |

## 6. Claims I checked and found sound

- **Tenant isolation (R-088, R-264, R-075).** `ctx()` checks membership before anything else; every sub-resource query filters by `workspace_id`. The builder's route sweep is genuine and can fail, but it only tests the victim's workspace URL. My complementary sweep (own workspace, victim's run, dataset, source, action, investigation, member and version IDs, including IDs inside request bodies) returned 404 on all 17 calls.
- **Token expiry and revocation (R-261).** Rotation kills the old token at once; expiry and revocation return 401; removing a member's last membership revokes the user. The test manipulates the stored expiry and would fail if the check were removed.
- **Approval bound to input (R-046).** The hash covers active dataset content hashes, the active model, action kind and payload. I approved a scenario, changed the reviewed model, and the apply was refused with 409 "the data changed after approval". Expiry and separation of duties are tested with real refusals.
- **PM4Py absent (R-123, R-204).** Confirmed in code, declared dependencies and the installed environment.
- **Tree-model discovery and conformance costs (R-201, R-211).** Correct on my own hand logs. The engine is r4pm (Inductive Miner and A* alignments on a Petri net built in `ptree.to_net`); the builder's hand-prepared expectations are genuine literals.
- **Theme system (R-057 to R-059).** The six presets carry exactly the specified swatches. 96 token variants are contrast-checked in unit tests; the browser test switches all 12 preset/scheme pairs during a paused run and measures contrast in the rendered page (4.5:1, and 7:1 in high contrast). Limits: the rendered audit covers one page; spacious density, reset and "set as workspace default" are not asserted.
- **No hardcoded outcomes (R-073, R-114).** The demo goes through the ordinary import path; my different-shaped input produced correct, different numbers.
- **Public log result (R-274).** Reproduced exactly from the file at `/tmp/pub/receipt.xes`. The file is not in the repository, so a third party cannot reproduce it without fetching it.

## 7. Screenshots against the reference images

Viewed: `map_1440`, `decision_1440`, `conformance_1440`, `investigate_1440`, `theme_neural-nexus_dark_1440`, `decision_390`, beside all three references. These are real renderings of live data, not the reference images.

**Departures from the references**
- Reference 1 (process discovery): no Start and End nodes; no KPI tiles on the map page; no zoom or full-screen control; no "why was there waiting time" explanation or evidence links beside the trace; no process or time-range selector. The forward edge reads 120 where the reference separates 100 from the 20 repeats.
- Reference 2 (change laboratory): a two-panel histogram instead of a density-plus-box view; no metric table (median, IQR, P90) beside the chart; the confounder panel sits far below the first viewport; no cohort selector or number-of-runs control; no outlier points.
- Reference 3 (conformance): no per-case aligned-trace table (the table is per variant); no trace inspector with per-event data-quality flags; no "incomplete" row in the deviation table; deviations lack share-of-cases and example columns. The appearance studio is a drawer without preview thumbnails of each theme's real colours in dark mode.

**Visible defects**
1. Conformance, 1440 px: the reviewed-model strip wraps; "Close" drops to a second row and a dangling arrow follows "Fulfill". The aligned-paths table shows no "Close" column.
2. Conformance: paths are identified by hashes ("V-2f393586") that wrap over two lines; the model is also shown as raw notation `→( Receive order, ↺( →( Verify, Approve ), τ ), … )`.
3. Investigate: step titles and results print raw JSON and Python dict text, for example `simulate: {"kind":"reduce_rework_wait","fraction":0.5}` and `{'kind': 'cap_rework_wait', 'cap_hours': 24.0}`.
4. Investigate and Decision lab: the narrow left column is empty for most of a 3,000-pixel page.
5. Decision lab: the box plot is two tiny marks on a wide empty axis (every loop span is 48 h, so the boxes collapse); the queue-view result is a dense run-on sentence.
6. Process map: a large blank band above and below the graph; the loop label ("20 ⟲ loop") is small and touches the curve.
7. Dark theme: the selected loop edge is drawn as a very heavy white dashed arc; a toast covers a table row.
8. 390 px: chart axis labels and the box-plot labels are too small to read; the "side by side" maps stack; header actions shrink to unlabelled glyphs; the navigation strip is cut mid-word ("Process m"); case identifiers wrap over two lines.

## 8. Register reconciliation

### Rows I would change

| Row | Builder | Mine | Why |
|---|---|---|---|
| R-048 | implemented / pass | implemented / **not run** | Verified by a scripted mock only (F-02) |
| R-055 | implemented / pass | implemented / **unstable** | Its only browser check fails intermittently (F-06) |
| R-084 | implemented / not run | **not run, not implemented** | A verification activity that never happened (F-10) |
| R-107 | implemented / pass | **partial** | STATUS.md and COMPLETION_REPORT.md are stale (F-09) |
| R-110 | implemented / pass | **partial** | Missing reference elements listed in its own limitation |
| R-112 | implemented / pass | **partial** | Same; no per-case alignment or per-event quality flags |
| R-122 | missing / not run | **partial** | This audit exists, but by an AI of the same model family; no human or third party |
| R-212 | implemented / pass | **partial** | Deviation kinds wrong for branches; out-of-order end invisible (F-05) |
| R-222 (critical) | implemented / pass | **partial** | Fixed rule script offline; model path mock-only (F-01, F-02) |
| R-223 | implemented / pass | **partial** | Hypotheses are selected from five fixed kinds, not generated |
| R-226 | implemented / pass | **partial** | Three fixed candidate interventions |
| R-227 (critical) | implemented / pass | **partial** | Validation is not independent (F-08) |
| R-228 | implemented / pass | implemented / **not run** | No provider ever called; Groq and Ollama not even mocked |
| R-229 (critical) | implemented / not run | **missing / not run** | Never done (F-10) |
| R-230 | implemented / pass | implemented / **not run** | The "4 calls for 6 steps" figure comes from a script written by the test author |
| R-262 | implemented / pass | **partial** | Lockout of valid users; in-memory, per address (F-04) |
| R-263 | implemented / pass | **partial / fail** | Bypass demonstrated (F-03) |
| R-286 (critical) | implemented / not run | **missing / not run** | Never done (F-10) |
| R-291 | implemented / pass | **partial** | Omissions below |
| R-292 (critical) | missing / not run | **implemented / pass** | This report, with the caveat in R-122 |

R-276 and R-277 are already "partial"; their verification should read **inconclusive**, not pass (F-07).

### Requirements missing from the register (added to the denominator)

| New ID | Source | Status |
|---|---|---|
| A-01 | Master §8.4: lockfiles | Partial — front end only; no Python lockfile |
| A-02 | Brief Phase 8: updated COMPLETION_REPORT.md | Missing — the report predates the advanced work |
| A-03 | Master §10: never conceal failing or flaky tests; suite reproducible | **Fail** — undisclosed intermittent failure |
| A-04 | Brief Phase 8: deliver the updated repository ZIP | Not verified — a `FLOWMIND.zip` exists outside the repository; I did not open or compare it |

Also noted, without adding rows: R-222 and R-223 fold four separate brief items together (tool selection, dynamic decomposition, competing hypotheses, alternative explanations), which hides partial delivery behind single rows; the ID gap at R-225 suggests a merged row.

### Corrected counts

| | N | Implemented I | Verified V |
|---|---|---|---|
| Builder | 147 | 129 | 117 |
| Reclassified to partial or missing (R-107, R-110, R-112, R-212, R-222, R-223, R-226, R-227, R-262, R-263, R-291) | | −11 | −11 |
| Verification activities never done (R-084, R-229, R-286) | | −3 | 0 |
| Mock-only or unstable verification (R-048, R-055, R-228, R-230) | | 0 | −4 |
| R-292 completed by this audit | | +1 | +1 |
| Four added rows | +4 | 0 | 0 |
| **Mine** | **151** | **116** | **103** |

Implementation coverage 116/151 = 76.8212%. Verified coverage 103/151 = 68.2119%.

## 9. Real integrations, mocks and untested paths

| Area | Status |
|---|---|
| CSV import, mining, simulation arithmetic, exports, SQLite persistence, migrations at start-up | Real, executed |
| r4pm (Inductive Miner, alignments, fitness, precision) | Real local library, executed |
| Browser flows in Chromium at 390, 768 and 1440 px | Real, executed; one flaky test |
| Read-only SQLite source | Real, executed by the builder's tests; I did not probe it further |
| Public event log | Real file, reproduced; not shipped |
| Hugging Face adapter | **Mocked transport only** |
| Model planner | **Scripted mock only** |
| Groq, Ollama | **Never exercised, not even mocked** |
| PostgreSQL source and database | **Code never executed** |
| Docker image and Compose | **Never built** |
| Windows and PowerShell setup | **Never run** |
| CI workflow | **Never run** |
| XES and CSV upload through the web interface | **Not tested** |
| Competitor comparison | **None hands-on** |

## 10. Suggested fixes, each with an acceptance test

1. **Confine demo visitors (F-03).** Refuse `POST /api/workspaces` for `is_demo` users, or apply the demo ceilings by user as well as by workspace kind. *Test:* with a demo token, `POST /api/workspaces` returns 403; an upload over the demo cap returns 413 in any workspace that user can reach.
2. **Fix the authentication limiter (F-04).** Validate the token first and count only failures; never refuse a valid token because of other clients' failures; take the client address from a configured trusted proxy header. *Test:* 11 bad tokens then one valid token from the same address → the valid one returns 200 and the 11th bad one returns 429.
3. **Make the suite deterministic (F-06).** Scope the locator at `test_browser.py:294` to the review list and use an exact name. *Test:* 20 consecutive full runs exit 0; record the log in `docs/verification/`.
4. **End-activity handling in conformance (F-05a).** Let a reviewed model declare several end activities, and report a case that contains the end activity before its last event as an ordering deviation instead of "incomplete". *Test:* my traces `S B1 Q E P` and `E S B1 P Q` each appear in the conformance variants with cost 2 and an `out_of_order` deviation.
5. **Deviation kinds for branches (F-05b).** Add an `exclusive_choice_violated` kind and stop reporting an optional branch as a required step. *Test:* `S B1 B2 P Q E` yields that kind; `S P Q E` yields "one of B1, B2 not logged".
6. **Verify the model planner for real (F-01, F-02).** With a supplied key, run complete investigations on at least three objectives and two datasets; store request and response metadata, tool sequences, tokens and cost. *Test:* a recorded trace in which a real model's tool sequence differs between objectives and its summary passes the number check; R-229 and R-286 move to pass only then.
7. **Either make the offline planner honest or better (F-01).** Rename it in the interface and documents to "rule-based investigation", and return "objective not understood" for unclassifiable input instead of running the default script. *Test:* the objective "asdf qwer zxcv" produces no recommendation and an explicit message.
8. **Independent validation (F-08).** Recompute the headline figures from the stored original file with a routine that shares no code with `engine` (the csv-only counter in the acceptance test is the pattern). *Test:* corrupt `build_cases` in a mutation test and confirm validation fails.
9. **Non-circular evaluation (F-07).** Use scenarios authored by someone other than the planner's author, or a labelled public log; drop the simulation-error figure or replace it with a generator in which the assumed fraction is not the only source of error. *Test:* the evaluation report states who wrote the labels and the result changes when planner thresholds change.
10. **Update the stale documents (F-09)** and add rows A-01 to A-04. *Test:* `STATUS.md` and `COMPLETION_REPORT.md` cite the current commit, 151 rows and the actual pass and fail history.
11. **Add a Python lockfile (F-15).** *Test:* a clean install from the lockfile in a fresh virtualenv passes the suite.
12. **Strengthen the PM4Py test (F-12).** Check `importlib.metadata` distributions and `pyproject.toml`, and match `pm4py` as a module name. *Test:* adding `pm4py` to the dependencies makes it fail.
13. **Visual defects (section 7).** Format policies as sentences in the Investigate page; stop the model strip wrapping at 1440 px; add the Close column; raise chart label sizes at 390 px. *Test:* a browser assertion that no step title contains `{` and that chart label font size is at least 11 px at 390 px.

## 11. What I could not verify

- Any live model behaviour: Hugging Face, Groq, Ollama, token counts, cost, latency, provider failure against a real service.
- Docker build and Compose start-up; PostgreSQL as source or application database; Windows and PowerShell; the CI workflow; the GitHub upload scripts.
- A clean install from scratch (I used the prepared virtualenv and the prebuilt `frontend/dist`); I did not rebuild the front end or run the type check or linter.
- Whether the acceptance fixture was written before the engine, and whether the register was ever frozen (the builder records R-120 as failed).
- The queue simulation's validity (R-030), migration downgrade (R-031), the event stream's reconnect behaviour under a real network (R-086), interrupted-run recovery beyond the builder's test (R-087), and the sample trace beyond its shape (R-042).
- Screen-reader behaviour, real keyboard-only use beyond the builder's test, and contrast on pages other than the process map.
- The 30 screenshots I did not open, and all 12 theme screenshots except one.
- The licence terms of r4pm's bundled Rust dependencies and of the public log.
- The contents of `FLOWMIND.zip`.
- Behaviour on real customer data of any kind. Everything measured here is synthetic except one public log with no ground truth.
