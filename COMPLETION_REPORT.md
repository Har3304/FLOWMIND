# COMPLETION REPORT — FLOWMIND

Dated 20 December 2026. Code verified at commit `0189252`; documents were committed afterwards. Builder's self-assessment, followed by the outcome of a fresh-context audit (section 8).

## 1. Executive verdict

**Demo-ready** for an offline demonstration on synthetic data, on Linux. **Not a client-pilot candidate. Genuine model-driven agentic functionality is NOT claimed:** no model provider has ever been called by this system.

What now works end to end, through the real API and a real browser: import → validation → discovery of a process model with branches, loops, optional and parallel steps → conformance against a reviewed model of the same kind → assumption editing and simulation → side-by-side comparison → an investigation that chooses its own steps from the question and from what it finds → approval-controlled proposals → projection versus a later period → export. Sign-in tokens now expire and can be revoked; requests are rate-limited and audited.

Top unresolved risks:
1. **The agentic layer is verified only offline and with a scripted mock.** Offline it is a rule policy written by the author. Whether a real model plans well, at what cost, is unknown (R-229, R-286).
2. **Nothing was deployed.** Windows, Docker, PostgreSQL and the CI workflow were never executed; single sign-on is evaluated on paper only.
3. **Evidence is mostly synthetic and same-author.** On the one public log, the default "one end step" rule excluded 606 of 1434 cases and discovery showed no fitness advantage over a simple baseline.

## 2. Scope and completion

Register: `docs/REQUIREMENTS_MATRIX.md`, `docs/requirements.json`. **Denominator change: 90 → 151.** The original 90 are preserved; 57 were added for the advanced brief. Nothing was removed. R-091 (OMNI adapter) remains enumerated as not applicable. The first register was written after the first build, not frozen before it (R-120, still recorded as failed).

| Level | N | Implemented I | Implementation coverage I/N | Verified V | Verified coverage V/N | Partial | Missing | Failed | Blocked | Not run |
|---|---|---|---|---|---|---|---|---|---|---|
| all | 151 | 122 | 122/151 = 80.7947% | 109 | 109/151 = 72.1854% | 25 | 4 | 1 | 6 | 17 |
| original 90 | 90 | 78 | 78/90 = 86.6667% | 73 | 73/90 = 81.1111% | 10 | 2 | 1 | 3 | 6 |
| added 19 Dec (advanced brief) | 57 | 41 | 41/57 = 71.9298% | 34 | 34/57 = 59.6491% | 14 | 2 | 0 | 3 | 10 |
| critical | 33 | 29 | 29/33 = 87.8788% | 29 | 29/33 = 87.8788% | 2 | 2 | 0 | 0 | 2 |
| core | 110 | 87 | 87/110 = 79.0909% | 78 | 78/110 = 70.9091% | 21 | 2 | 1 | 5 | 11 |
| enhancement | 8 | 6 | 6/8 = 75.0000% | 2 | 2/8 = 25.0000% | 2 | 0 | 0 | 1 | 4 |

**Critical capability readiness.** Of 33 critical requirements, 29 are verified. Not verified: R-222 and R-227 (downgraded to partial by the audit), R-229 and R-286 (no live provider run). These are counts of requirements, not measures of quality.

Reclassified original requirements (audit trail):

| ID | Was | Now | Reason |
|---|---|---|---|
| R-027 | missing/not run | implemented/pass | Model discovery restored without PM4Py |
| R-029 | implemented/pass | implemented/pass | Extended to branches, loops, optional and parallel steps |
| R-111 | partial/pass | implemented/pass | Side-by-side maps, box plots and per-case table added |
| R-048 | partial/pass | implemented/pass | Model planner added; previously one explanation call |
| R-088 | implemented/pass | implemented/pass | Was verified by sampled paths; now an exhaustive sweep of every workspace route and method |
| R-066 | implemented/pass | partial/pass | Over-generous earlier classification corrected |
| R-040 | partial/pass | partial/pass | Clarified |
| R-084 | implemented/not run | implemented/not run | Re-checked: still not run |
| R-031 | implemented/pass | implemented/pass | Second migration added and downgrade exercised |
| R-048 | implemented/pass | implemented/not run | Audit: verified by a scripted mock only |
| R-055 | implemented/pass | implemented/pass | Audit: its browser check was intermittently failing (ambiguous locator). Fixed after the audit; 3 consecutive full runs pass; not re-audited |
| R-084 | implemented/not run | missing/not run | Audit: a verification activity that never happened |
| R-110 | implemented/pass | partial/pass | Audit: reference elements missing (Start/End nodes, zoom, narrative card) |
| R-112 | implemented/pass | partial/pass | Audit: no per-case alignment table or per-event quality flags |
| R-122 | missing/not run | partial/pass | Audit: a fresh-context audit now exists, by an AI of the same model family; no human or third party |
| R-212 | implemented/pass | partial/pass | Audit: choice violations were mislabelled and a case ending out of order is classed incomplete. Mislabel fixed after the audit (test_choice_violation_is_not_called_a_repeat); the end-step issue remains |
| R-222 | implemented/pass | partial/pass | Audit: offline it is a fixed rule script; the model path is mock-only |
| R-223 | implemented/pass | partial/pass | Audit: hypotheses are chosen from five fixed kinds, not generated |
| R-226 | implemented/pass | partial/pass | Audit: three fixed candidate interventions |
| R-227 | implemented/pass | partial/pass | Audit: validation shares case assembly with the engine and re-runs the same seeded function |
| R-228 | implemented/pass | implemented/not run | Audit: no provider ever called; Groq and Ollama not even mocked |
| R-229 | implemented/not run | missing/not run | Audit: never done |
| R-230 | implemented/pass | implemented/not run | Audit: the call-count figure comes from a script written by the test author |
| R-262 | implemented/pass | implemented/pass | Audit: valid users were locked out by others' failures. Fixed after the audit (test_auth_rate_limit_and_demo_rate_limit now asserts a valid token still works); still in-memory and per address; not re-audited |
| R-263 | implemented/pass | implemented/pass | Audit: a demo visitor could create unlimited workspaces and bypass ceilings. Fixed after the audit (test_demo_visitor_cannot_escape_demo_ceilings); not re-audited |
| R-286 | implemented/not run | missing/not run | Audit: never done |
| R-291 | implemented/pass | partial/pass | Audit: four requirements were missing from the register; added below as A-01 to A-04 |
| R-292 | missing/not run | implemented/pass | Audit completed |
| R-276 | partial/pass | partial/not run | Audit: results are inconclusive rather than passing |
| R-277 | partial/pass | partial/not run | Audit: simulation error is a closed-form identity; scenarios mirror the planner's rules; the baseline ties on action |
| R-107 | implemented/pass | implemented/pass | Audit: STATUS.md and COMPLETION_REPORT.md were stale at audit time; regenerated after the audit |

## 3. What changed in this phase

| Phase | Delivered | Evidence | Honest limit |
|---|---|---|---|
| 1 Discovery | Inductive Miner through r4pm; trees with sequence, choice, parallel, loop, optional | `test_discovery_recovers_known_structures`; 35/35 structures in the evaluation | Clean synthetic logs. Alpha+++ exists in r4pm but was not used or evaluated |
| 2 Conformance | Alignments on the Petri net of a reviewed tree; fitness, precision, four deviation kinds, valid alternative paths | `test_tree_conformance_hand_prepared_expectations` (8 hand-worked cases) | Deviation kind right on 87.0% of labelled synthetic cases; incomplete cases are excluded, not prefix-checked; an activity may appear once per model |
| 3 Agentic layer | Tool registry, rule planner (offline), model planner (JSON actions, validated, budgeted), hypotheses, evidence requests, simulation comparison, enforced validation | 8 tests in `test_security_agent.py` | **Model planner tested with a scripted mock only.** Offline "language understanding" is keyword matching |
| 4 Interface | Investigate page, side-by-side maps, box plots, per-case table, scenario comparison, model tree and version history, access and audit panel | 10 browser tests, 40 screenshots | Scenario comparison table and the new pages' contrast have no automated check |
| 5 Security | Token expiry, rotation, revocation, member removal, failed-sign-in and demo rate limits, per-token request ceiling, demo resource ceilings, audit log, exhaustive cross-tenant route sweep | 6 tests | Limits are in-memory per process; tokens still sit in browser session storage; no SSO |
| 6 Evaluation | Hand-written ground-truth trees, independent sampler and oracle, simple baseline, 40 planted scenarios, one public log | `docs/evaluation-report.md` | Same author; partly circular; no model arm |
| 7 Deployment | Linux clean install re-verified | `clean_install_no_credentials.log` | Everything else blocked or not run (`docs/verification/environment_blockers.txt`) |
| 8 Audit | Register reconciled; fresh-context audit completed; its findings acted on | `AUDIT_REPORT.md`, section 8 | AI reviewer of the same model family; post-audit fixes not re-audited |

## 4. Test and build evidence

History: first checkpoint 17 tests; second 19; third 51; 69 at the audit; now 72. Removed along the way: `test_builtin_miner_matches_pm4py` (it compared against PM4Py, which the owner had removed). Its independently defined substitutes are `test_alignment_against_hand_prepared_expectations` (expected costs worked out by hand) and `test_no_pm4py_dependency`; both pass. No other test was removed. One assertion was relaxed deliberately: the r4pm cross-check may be absent in a minimal install (it is now a declared dependency, so it is present in practice).

Final run (Linux, Python 3.13.18, Node 22.23.5, Chrome for Testing 158), logs in `docs/verification/`:

| Command | Result | Exit | Log |
|---|---|---|---|
| `ruff check flowmind tests` | clean | 0 | `ruff.log` |
| `npx tsc --noEmit` | clean | 0 | `frontend_typecheck.log` |
| `npx vitest run` | 98 passed, 0 failed, 0 skipped | 0 | `frontend_unit.log` |
| `npm run build` | built | 0 | `frontend_build.log` |
| `python -m pytest -v` | **72 collected: 72 passed, 0 failed, 0 skipped, 0 xfailed, 0 errors — three consecutive runs** | 0 | `pytest_full_run1.log` to `pytest_full_run3.log` |
| the audit's own runs | 3 of 6 full runs had one failing browser test (since fixed) | 1 | `AUDIT_REPORT.md` |
| fresh virtualenv installed from `requirements.lock`, no credentials, no browser | 62 passed | 0 | `clean_install_no_credentials.log` |
| `python -m flowmind.cli demo` | 960 observed, 480 modelled | 0 | `cli_demo.log` |
| `python scripts/evaluate.py receipt.xes` | completed in about 5 s | 0 | `evaluation.log` |

Defects found and fixed in this phase: a flaky browser test, a demo-ceiling bypass and a lockout of valid users (all found by the audit); an endless loop in the evaluation's own case generator; four wrong test selectors or expectations. No product assertion was weakened.

Not executed, and why: Docker (daemon unavailable), PostgreSQL (no server), Windows and PowerShell (no machine), CI (needs GitHub), live providers (no credentials), the GitHub push scripts (no account).

## 5. Provider evidence

| Provider | Configured here | Live-verified | Mocked | Notes |
|---|---|---|---|---|
| Offline (default) | yes | yes — zero requests | — | every figure in this report |
| Hugging Face | no | **no** | yes | request shape, usage parsing, retries, cooldown, ceilings; planner protocol with scripted replies |
| Groq | no | **no** | no | shares the OpenAI-style path; never exercised |
| Ollama | no | **no** | no | separate request shape; never exercised |

Live requests: 0. Tokens: 0. Cost: 0. In the scripted planner test, 4 model calls drove 6 tool steps; an invalid tool, a forbidden policy, a non-JSON reply and an invented number were all refused, and validation was enforced by the executor. That shows the fences work. It does not show that a real model would investigate well.

## 6. Evaluation and its limits

Full detail: `docs/evaluation-report.md`. Headlines: structure recovered on 35/35 synthetic logs; conformance verdict right on 1276/1276 labelled traces and deviation kind on 948/1090; on 40 planted scenarios the investigation chose the right action 40/40 and named the cause 39/40, against 30/40 and 20/40 for the fixed pipeline and **40/40 and 20/40 for a one-line baseline**; simulation error 24.0% under a fixed 50% assumption. Limits: synthetic, same author, partly circular; no model arm; tokens and cost unmeasured. On the public log the end-step default excluded 42% of cases and discovery did not beat the baseline on fitness. No causal or financial claim is made.

## 7. Interface, security and deployment

- **Interface.** Twelve theme variants measured in the browser: worst text contrast 4.52:1, no overlaps, no horizontal overflow. Known defects: heavy selected loop edge in dark themes; small histogram labels at 390 px; the alignment view is a list, not an overlay on the model; box plots show no outlier points; the Investigate page polls instead of streaming; reference-image details still absent (Start/End nodes, zoom, date filters, cohort selector).
- **Security.** Implemented and tested: see phase 5 above and `docs/threat-model.md`. Not done: SSO (`docs/sso-evaluation.md`), cookie sessions with CSRF protection, distributed rate limiting, tamper-evident audit, penetration test, dependency CVE scan.
- **Deployment.** Verified: Linux clean virtualenv. Unverified: everything else.

## 8. Fresh-context audit

A separate reviewer with no knowledge of this session audited the repository against the master prompt, the advanced brief, the reference images, the source and the test artifacts. **It was an AI in a fresh context, of the same model family as the builder — not a human and not a third party.** Its full report is `AUDIT_REPORT.md`. It was interrupted once by a usage limit and resumed.

**Its verdict: demo-ready (offline, synthetic data, Linux only); not a pilot candidate; neither "genuine agentic functionality" nor "client-pilot readiness" may be claimed.** I accept that verdict.

What it confirmed: the acceptance numbers, reproduced with its own counter (100 / 20 / 120 / 960, 480 at 50%, 240 at 25%); discovery on its own hand-made branch and parallel log; tenant isolation under its own 17-route sweep; token expiry and revocation; approval binding; absence of PM4Py; theme swatches and contrast.

What it found, and what happened next:

| Finding | Accepted? | Action |
|---|---|---|
| Offline planner is a fixed rule script: gibberish, French and unrelated questions all produced the same 12 steps and "trial change" | Yes | R-222, R-223, R-226 downgraded to partial. The page now states when an objective was not recognised. The planner itself is unchanged |
| Model planner verified only by a scripted mock; "implemented" was claimed for live runs that never happened | Yes | R-048, R-228, R-230 set to not run; R-084, R-229, R-286 set to missing |
| A demo visitor could create unlimited workspaces and bypass demo ceilings | Yes | **Fixed**, with a test |
| Ten bad tokens from one address locked out valid users at that address | Yes | **Fixed**, with a test. Limits remain in-memory and per address |
| The suite was flaky: 3 of its 6 full runs failed on one browser test, undisclosed | Yes | **Fixed** (ambiguous selector). Three consecutive full runs now pass. I had only ever reported single runs |
| Choice violations labelled "repeated step"; a case ending out of order is silently classed incomplete | Yes | Label **fixed**, with a test. The end-step issue remains |
| "Independent validation" shares case assembly with the engine and re-runs the same seeded function | Yes | R-227 downgraded to partial |
| Simulation error equals a closed-form identity; scenarios mirror the planner's rules; baseline ties 40/40 | Yes | R-276, R-277 set to not verified. The evaluation report already said most of this; the identity point is the auditor's |
| STATUS.md and COMPLETION_REPORT.md were stale; four requirements missing from the register | Yes | Regenerated; A-01 to A-04 added (Python lockfile now exists) |
| R-110, R-112 marked implemented despite missing reference elements; raw JSON shown on the Investigate page | Yes | Downgraded to partial; the JSON is now rendered in words |

Coverage, three ways:

| | N | Implemented | Verified |
|---|---|---|---|
| Builder, before the audit | 147 | 129 (87.76%) | 117 (79.59%) |
| **Auditor's corrected figures** | **151** | **116 (76.82%)** | **103 (68.21%)** |
| After the post-audit fixes above (builder's count; **the fixes were not re-audited**) | 151 | 122 (80.79%) | 109 (72.19%) |

The auditor could not verify: live providers, Docker, PostgreSQL, Windows, CI, a clean install, or the delivered ZIP.


## 9. Remaining defects and limitations, in order

**Blocking a pilot**
1. No live model run of the investigation layer (R-229, R-286). Acceptance: one complete investigation with a real provider, recorded with model, calls, tokens, latency and cost, and its recommendation compared with the offline planner's.
2. Deployment never executed (R-282 to R-285). Acceptance: `docker compose up` serves `/api/health`; the suite passes on Windows and against PostgreSQL; CI is green.
3. Identity (R-269). Acceptance: OIDC sign-in with role mapping, tested for expiry and removal.
4. Real data. Acceptance: the pilot plan run on one buyer process with the threshold agreed beforehand.

**Major**
5. Single end-step default mislabels complete cases on real logs (`engine.build_cases`). Acceptance: on the public log, with configured end steps, fewer than 5% of cases are incomplete.
6. Deviation kind accuracy 87% (`engine.conformance_tree`). Acceptance: ≥95% on the labelled set, or kinds reported as alternatives when ambiguous.
7. Incomplete cases are not checked as prefixes (R-213).
8. Offline objective interpretation is keyword matching (R-221).
9. Rate limits and ceilings are per process.

**Minor**
10. Interface defects in section 7; scenario comparison untested (R-247); loading, stale and retry states untested (R-069).
11. Brief export ignores the active theme; cancellation only between steps; pipeline tool permissions declared, not enforced (R-040).

## 10. Reproduction and handover

Commands: `STATUS.md`, `README.md`. GitHub upload: `GITHUB_UPLOAD.md`. Matrix: `docs/REQUIREMENTS_MATRIX.md` (regenerate with `python scripts/render_matrix.py`). Licence audit: `docs/licensing.md`, `sbom.cdx.json`. **FLOWMIND has no licence; the owner has not chosen one.**

Continuation prompt: "In the FLOWMIND repository, set FLOWMIND_LLM_PROVIDER=huggingface with a model and key in an untracked .env, switch a workspace to assisted mode, run one investigation with planner=model, save the state JSON and usage under docs/verification/, compare its steps and recommendation with the rules planner on the same dataset, and update R-229 and R-286."
