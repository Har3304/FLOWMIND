# Requirements matrix

Self-assessed at commit `0189252`; see AUDIT_REPORT.md for the fresh-context audit of these claims. Statuses: implementation = implemented / partial / missing; verification = pass / fail / not run / blocked. A mock never counts as live verification.

## Denominator
The first register had 90 requirements (R-001 to R-124) and was written after the first build. It is preserved. 57 requirements (R-201 to R-294) were added for the advanced brief of 19 December. The audit found four omitted requirements, added as A-01 to A-04. Total 151. Nothing was removed. Classifications below follow the audit; where a defect was fixed afterwards the row says so and says it was not re-audited. One item stays enumerated as not applicable (R-091, OMNI adapter).

## Audit trail of reclassified original requirements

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

## Counts

| Level | N | Implemented I | Verified V | Partial | Missing | Failed | Blocked | Not run |
|---|---|---|---|---|---|---|---|---|
| all | 151 | 122 | 109 | 25 | 4 | 1 | 6 | 17 |
| original 90 | 90 | 78 | 73 | 10 | 2 | 1 | 3 | 6 |
| added 19 Dec (advanced brief) | 57 | 41 | 34 | 14 | 2 | 0 | 3 | 10 |
| added by the audit | 4 | 3 | 2 | 1 | 0 | 0 | 0 | 1 |
| critical | 33 | 29 | 29 | 2 | 2 | 0 | 0 | 2 |
| core | 110 | 87 | 78 | 21 | 2 | 1 | 5 | 11 |
| enhancement | 8 | 6 | 2 | 2 | 0 | 0 | 1 | 4 |

## Register

| ID | § | Priority | Requirement | Implementation | Verification | Environment | Evidence | Limitation |
|---|---|---|---|---|---|---|---|---|
| R-001 | 1 | critical | Change laboratory: select costly variant, isolate comparable cases, simulate, compare with later observations | implemented | pass | synthetic; browser + API | backend/tests/test_browser.py::test_editable_assumption_runs_live_and_changes_result; backend/tests/test_api.py::test_projection_versus_observation_record |  |
| R-002 | 1 | core | Confounders and uncertainty shown | implemented | pass | synthetic | backend/tests/test_api.py::test_projection_versus_observation_record; engine.cohort_check | Only logged attributes; bootstrap covers case sampling only |
| R-003 | 1 | core | First session: one decision, evidence, editable assumption, export | implemented | pass | browser | backend/tests/test_browser.py::test_first_viewport_labels_match_api |  |
| R-004 | 1 | enhancement | Reason to return on day two | implemented | pass | browser | projection card, saved runs, stale flag; backend/tests/test_browser.py::test_editable_assumption_runs_live_and_changes_result | Stale flag not asserted in a browser test |
| R-005 | 1 | critical | Fresh workspace and isolated demo workspace; customer accounts never seeded | implemented | pass | API | backend/tests/test_api.py::test_fresh_workspace_is_empty_and_never_seeded |  |
| R-010 | 2 | core | docs/competition.md: date, URL, capability, limits, difference, reproducible test; overlap reported honestly | implemented | pass | document review | docs/competition.md | No hands-on competitor test; several vendor pages unverified |
| R-011 | 2 | core | Reproducible comparison test executed on competitors | missing | not run | — | docs/competition.md §5 | Needs competitor licences/accounts |
| R-020 | 3 | critical | CSV ingestion with mapping | implemented | pass | API | backend/tests/test_api.py::test_real_input_path_and_changed_input |  |
| R-021 | 3 | core | XES ingestion | implemented | pass | unit | backend/tests/test_acceptance.py::test_xes_and_entity_attack | XES upload through the UI not exercised; unit and API-refusal only |
| R-022 | 3 | core | Read-only database source (SQLite) | implemented | pass | local integration | backend/tests/test_api.py::test_sql_source_read_only; backend/tests/test_acceptance.py::test_sql_read_only |  |
| R-023 | 3 | enhancement | Read-only database source (PostgreSQL) and PostgreSQL as app database | partial | blocked | — | ingest.read_sql; .env.example | No PostgreSQL server available; code path never executed |
| R-024 | 3 | core | Map lifecycle, time zone, resource alias, stable event ID | partial | pass | unit | backend/tests/test_acceptance.py::test_timezone_normalised; test_quality_duplicates_ties_malformed_adversarial | Start events are stored but not used to split waiting from working time |
| R-025 | 3 | critical | Quarantine ambiguous ties; reviewed resolution | implemented | pass | unit + API | backend/tests/test_acceptance.py::test_tied_cases_quarantined_and_counts_stable_across_reloads; backend/tests/test_api.py::test_correction_creates_revertible_version_and_originals_stay_untouched |  |
| R-026 | 3 | critical | Discover directly-follows graph (spec said PM4Py; replaced by owner decision 19 Dec) | implemented | pass | unit | backend/tests/test_acceptance.py::test_edges_match_traces; test_no_pm4py_dependency | In-house scan instead of PM4Py |
| R-027 | 3 | core | Discover process models (e.g. inductive miner) | implemented | pass | unit + synthetic evaluation | backend/tests/test_acceptance.py::test_discovery_recovers_known_structures; scripts/evaluate.py | Inductive Miner via r4pm; duplicate labels, inclusive choice and interleaving unsupported |
| R-028 | 3 | critical | Variant frequency, waiting times, rework | implemented | pass | unit | backend/tests/test_acceptance.py::test_counts |  |
| R-029 | 3 | critical | Conformance against a reviewed model | implemented | pass | unit + r4pm cross-check | backend/tests/test_acceptance.py::test_alignment_against_hand_prepared_expectations; test_conformance_omitted_and_out_of_order; backend/tests/test_acceptance.py::test_tree_conformance_hand_prepared_expectations | Sequence and tree models; tree alignments depend on r4pm |
| R-030 | 3 | core | Simulate queues separately | implemented | pass | unit | backend/tests/test_acceptance.py::test_queue_sim_paired_seeded_and_bounded | Calibration unvalidated; reviewer count is an assumption; no warm-up |
| R-031 | 3 | core | Versioned relational model and migrations | implemented | pass | local | .backend/alembic/versions/0001_schema_v1.py; applied at every test start | Two migrations; upgrade, downgrade to 0001 and upgrade again were run once on SQLite |
| R-032 | 3 | core | Keys, units, required fields, validity intervals, source of derived values specified | implemented | pass | document review | docs/data-contracts.md |  |
| R-033 | 3 | critical | Ingestion preview, corrections, duplicates, rejected-row reasons, provenance, reversible reprocessing | implemented | pass | API | backend/tests/test_api.py::test_correction_creates_revertible_version_and_originals_stay_untouched |  |
| R-034 | 3 | core | Originals stored separately from transformations | implemented | pass | API | same test (byte-for-byte check) |  |
| R-035 | 3 | critical | Typed boundary: observed / calculated / suggestion / decision | implemented | pass | API | backend/tests/test_api.py::test_surface_import_to_report (validation label audit) |  |
| R-036 | 3 | core | Quantities calculated in code; rounding only at presentation | implemented | pass | unit | backend/tests/test_acceptance.py::test_counts |  |
| R-040 | 4 | core | Roles with typed inputs, tool permissions, output schemas, stop conditions, shared run ID | partial | pass | API | runs.ROLES; backend/tests/test_api.py::test_surface_import_to_report | Run-pipeline tool permissions are declared, not enforced; the investigation layer does enforce its tool registry |
| R-041 | 4 | core | Deterministic checks and arithmetic; model calls only where useful; one call rather than a swarm | implemented | pass | mocked provider | backend/tests/test_api.py::test_assisted_run_uses_one_model_call_and_rejects_unsupported_numbers |  |
| R-042 | 4 | core | Sample trace: decision, tool, parameters, result, evidence, duration, cost; no hidden reasoning | implemented | pass | offline | docs/verification/sample_trace.json |  |
| R-043 | 4 | critical | No labour-cost or causal-savings claim; no employee scoring; incomplete cases visible | implemented | pass | unit + browser | backend/tests/test_acceptance.py::test_incomplete_visible_but_excluded; brief text asserted in backend/tests/test_api.py::test_surface_import_to_report | Resource aliases are shown per event, never aggregated |
| R-044 | 4 | critical | Offline, assisted and bounded-automation modes; unavailable functions stated | implemented | pass | API + browser | backend/tests/test_api.py::test_modes |  |
| R-045 | 4 | core | Mode switch preserves validated work and rechecks pending actions | implemented | pass | API | backend/tests/test_api.py::test_modes |  |
| R-046 | 4 | critical | Approval bound to input hash, action, reviewer, expiry; invalidated when data changes | implemented | pass | API | backend/tests/test_api.py::test_approval_bound_to_input_and_invalidated_by_data_change; test_approval_expiry_and_separation_of_duties |  |
| R-047 | 4 | core | Seven agent roles named in the 19 Dec instruction | implemented | pass | API | backend/tests/test_api.py::test_surface_import_to_report (7 steps, 7 traces) | Roles are deterministic functions, not autonomous agents |
| R-048 | 4 | enhancement | Model used for ambiguous requirements, investigation planning, evidence-backed recommendations | implemented | not run | mocked provider | backend/tests/test_security_agent.py::test_model_planner_chooses_tools_and_numbers_stay_deterministic; test_model_planner_is_fenced | Model planning verified with a scripted mock only; see R-229 for the live requirement |
| R-050 | 5 | core | Process map: edge thickness by count, optional delay shading | implemented | pass | browser | backend/tests/test_browser.py::test_map_selection_trace_and_graph_data_agreement |  |
| R-051 | 5 | core | Select a loop to open anonymised case traces | implemented | pass | browser | same test |  |
| R-052 | 5 | core | Observed and simulated distributions on matched axes; sortable edge table | implemented | pass | browser + API | same test; histogram totals in backend/tests/test_api.py::test_surface_import_to_report |  |
| R-053 | 5 | core | Field Notes default; own information architecture; opens on the main task | implemented | pass | browser | backend/tests/test_browser.py::test_first_viewport_labels_match_api |  |
| R-054 | 5 | core | Demo entry, workspace switcher, import/connect, saved runs, evidence, review history, settings, role-appropriate exports | implemented | pass | browser + API | backend/tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states; backend/tests/test_api.py::test_roles_and_presenter_redaction | File upload through the UI not automated |
| R-055 | 5 | core | Context-aware Ask panel, evidence links, preview before change | implemented | pass | browser | backend/tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states | Fixed question set; no free-text questions |
| R-056 | 5 | critical | Presenter view hides sensitive details at the API boundary | implemented | pass | API + browser | backend/tests/test_api.py::test_roles_and_presenter_redaction |  |
| R-057 | 5 | core | Six presets with the specified swatches | implemented | pass | unit | frontend/src/theme.test.ts (native swatches) |  |
| R-058 | 5 | core | Light and dark variant of every preset through semantic tokens | implemented | pass | unit + browser | theme.test.ts (96 variants); backend/tests/test_browser.py::test_six_presets_light_dark_contrast_and_state_preserved |  |
| R-059 | 5 | core | System mode, high contrast, density, motion, type size, validated custom accent | implemented | pass | browser | backend/tests/test_browser.py::test_reduced_motion_and_theme_import_validation; six-preset test | Spacious density not asserted |
| R-060 | 5 | enhancement | Chart palettes, patterns, tooltips, tables, dialogs, code blocks and exports themed | partial | pass | browser | styles.css; charts.tsx | The exported brief uses one fixed style, not the active theme |
| R-061 | 5 | core | Personal over workspace default; preview, undo, reset; versioned JSON import/export with strict validation | implemented | pass | browser + API | backend/tests/test_browser.py::test_reduced_motion_and_theme_import_validation; backend/tests/test_api.py::test_theme_prefs_validation | Reset button and 'set as workspace default' not clicked in a test |
| R-062 | 5 | core | No flash of the wrong theme on reload | implemented | pass | browser | six-preset test (scripts blocked, tokens still applied) |  |
| R-063 | 5 | core | Key interaction within the first viewport | implemented | pass | browser 1440x900 | backend/tests/test_browser.py::test_first_viewport_labels_match_api | Checked at 1440 only; at 390 the assumption is first but the result needs a scroll |
| R-064 | 5 | core | Animations reflect real state; no decorative delays or fictional agent activity | implemented | pass | browser | step states come from stored run events; backend/tests/test_browser.py::six-preset test | Judged by code review plus event-driven test |
| R-065 | 5 | critical | Selection, filters, scroll, unsaved edits and running tasks preserved when switching themes | implemented | pass | browser | backend/tests/test_browser.py::test_six_presets_light_dark_contrast_and_state_preserved |  |
| R-066 | 5 | core | Keyboard use, visible focus, non-colour cues, chart data tables, 4.5:1 text, touch targets | partial | pass | browser | backend/tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states; DOM contrast audit in theme_matrix | Small buttons are 32 px high and the check used a 30 px floor; no screen-reader test. Previously classed as fully implemented |
| R-067 | 5 | core | Verified at 390, 768 and 1440 px | implemented | pass | browser | backend/tests/test_browser.py::test_responsive_no_overflow_and_touch_targets |  |
| R-068 | 5 | core | Empty, partial, denied and offline states | implemented | pass | browser | backend/tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states; six-preset test |  |
| R-069 | 5 | enhancement | Loading, stale and retry states | implemented | not run | — | ui.tsx State; pages.tsx Stale | Present in code; no automated or witnessed check |
| R-070 | 6 | critical | Fixture: 100 orders, 20 repeat approval, 20%, 120 approval events, 960 extra case-hours, 480 modelled | implemented | pass | synthetic | backend/tests/test_acceptance.py::test_fixture_by_construction; test_counts; test_simulation_half |  |
| R-071 | 6 | core | Fixture and expected outputs in an independent test file, written first | implemented | pass | synthetic | backend/tests/test_acceptance.py | Same author and session as the engine |
| R-072 | 6 | core | One-click reset, step-through, editable alternative input, downloadable result | implemented | pass | API + browser | backend/tests/test_api.py::test_reset_and_missing_frontend; test_step_mode_cancel_resume_and_event_dedup | Reset button itself not clicked in the browser test |
| R-073 | 6 | critical | Demo uses the same service code as real inputs; no hardcoded outcomes | implemented | pass | API | backend/tests/test_api.py::test_real_input_path_and_changed_input |  |
| R-074 | 6 | core | Two boundary cases, one adversarial input, one missing dependency, changed-input regression | implemented | pass | unit + API | backend/tests/test_acceptance.py::test_boundaries; test_changed_input_regression; backend/tests/test_api.py::test_missing_r4pm_is_reported_not_hidden |  |
| R-075 | 6 | critical | Unauthorised user cannot retrieve a result by guessing an ID | implemented | pass | API | backend/tests/test_api.py::test_guessing_ids_and_tenant_isolation |  |
| R-076 | 6 | core | Variant accuracy, rework recall, case coverage, holdout error versus frequency-only, with numerators, seeds, raw results | implemented | pass | synthetic | scripts/benchmark.py; docs/benchmark-report.md | Synthetic generator of our own design; see report |
| R-077 | 6 | core | Buyer pilot plan with a threshold agreed beforehand | implemented | pass | document review | docs/pilot-plan.md | Proposal only; no buyer |
| R-080 | 7 | core | Python, FastAPI, Pydantic, SQLAlchemy migrations, SQLite, React + TypeScript; no paid service or GPU | implemented | pass | local | pyproject.toml; package.json |  |
| R-081 | 7 | core | Runs on Linux | implemented | pass | Linux, Python 3.13, Node 22 | docs/verification/*.log |  |
| R-082 | 7 | core | Runs on Windows 11 | partial | blocked | — | scripts/setup.ps1; CI matrix | No Windows machine; script never executed |
| R-083 | 7 | core | Provider adapter: Hugging Face first, Groq, Ollama, disconnected path; timeouts, retries, cooldown, ceilings, unknown prices | implemented | pass | mocked transport | backend/tests/test_api.py::test_provider_success_usage_and_unknown_price; test_provider_failure_retries_cooldown_and_ceilings | Groq and Ollama request shapes not exercised even with mocks; cancellation flag checked only between attempts |
| R-084 | 7 | core | Live provider call verified | missing | not run | — | — | No credentials supplied; live behaviour untested (unchanged) |
| R-085 | 7 | core | Typed API contracts: intake, validation, execution, progress, cancellation, review, replay, export | implemented | pass | API | docs/openapi.json (39 operations); test_api.py |  |
| R-086 | 7 | critical | Durable run ID, event stream with reconnect and sequence de-duplication, checkpoints | implemented | pass | API + browser | backend/tests/test_api.py::test_step_mode_cancel_resume_and_event_dedup |  |
| R-087 | 7 | core | Idempotency keys, transactions, interrupted-write handling | implemented | pass | API | backend/tests/test_api.py::test_real_input_path_and_changed_input; resume test | Cancel is honoured between steps, not inside one |
| R-088 | 7 | critical | Tenant and role permissions on every endpoint, job, file and export | implemented | pass | API | backend/tests/test_api.py::test_guessing_ids_and_tenant_isolation; test_roles_and_presenter_redaction; backend/tests/test_security_agent.py::test_every_workspace_route_refuses_another_tenant |  |
| R-089 | 7 | core | Untrusted input limits, sanitised rendering and spreadsheet exports, redacted logs, documented retention | implemented | pass | API + unit | backend/tests/test_api.py::test_upload_limits_and_malicious_files; test_log_redaction; docs/threat-model.md |  |
| R-090 | 7 | core | Self-contained; no publishing, messaging or paid provisioning | implemented | pass | clean install | docs/verification/clean_install_no_credentials.log |  |
| R-100 | 8 | core | Scope, architecture diagram, data contracts | implemented | pass | document review | docs/architecture.md; docs/data-contracts.md |  |
| R-101 | 8 | core | Docker Compose | implemented | blocked | — | Dockerfile; docker-compose.yml | Docker daemon not available here; never built |
| R-102 | 8 | core | Native setup for Bash and PowerShell | implemented | not run | — | scripts/setup.sh; scripts/setup.ps1 | Equivalent commands were run by hand on Linux; the scripts themselves were not |
| R-103 | 8 | core | Clean install with no credentials | implemented | pass | fresh virtualenv, Linux | docs/verification/clean_install_no_credentials.log | Found and fixed one test that needed the optional r4pm |
| R-104 | 8 | core | CI for the repository host | implemented | not run | — | .github/workflows/ci.yml | Never executed |
| R-105 | 8 | core | Generator, API docs, threat model, test and benchmark reports, screenshots, 90-second script | implemented | pass | document review | docs/ |  |
| R-106 | 8 | core | README leads with the decision, a real screenshot, one-command demo, measured outcome, limitations | implemented | pass | document review | README.md |  |
| R-107 | 8 | core | STATUS.md, requirement matrix, completion report | implemented | pass | document review | STATUS.md; this file; COMPLETION_REPORT.md |  |
| R-110 | 9 | core | Reference 1: graph, counts, delay shading, variant frequency, synchronised trace | partial | pass | browser | backend/tests/test_browser.py::test_map_selection_trace_and_graph_data_agreement | No Start/End nodes, no zoom control, no 'why waiting' narrative card |
| R-111 | 9 | core | Reference 2: matched distributions, editable assumptions, scenario results, map comparison, sample-case table | implemented | pass | browser | backend/tests/test_browser.py::test_investigation_maps_boxplot_case_table_and_model_views | Box plot shows five-number summary, no outlier points; no cohort selector |
| R-112 | 9 | core | Reference 3: reviewed model, trace comparison, deviations, data-quality flags, theme studio | partial | pass | browser | backend/tests/test_browser.py::test_responsive_no_overflow_and_touch_targets (conformance) | Data-quality flags are on the Import page, not beside each trace |
| R-113 | 9 | core | Themes and accessibility applied on all pages | implemented | pass | browser | theme matrix measured on the Process map page; responsive test on six pages | Contrast audit ran on one page per variant |
| R-114 | 9 | critical | No static reference image as a screen; no fabricated dashboard values | implemented | pass | browser | backend/tests/test_browser.py::test_first_viewport_labels_match_api |  |
| R-120 | 10 | core | Requirements register frozen before implementation | partial | fail | — | this file | Written after implementation, on 19 Dec; not frozen beforehand |
| R-121 | 10 | core | Raw verification outputs with command, time, exit code, versions, commit | implemented | pass | Linux | docs/verification/*.log |  |
| R-122 | 10 | core | Independent fresh-context verification | partial | pass | — | — | AUDIT_REPORT.md; AI reviewer, same model family as the builder |
| R-123 | licence | critical | PM4Py removed; dependency licences documented; software bill of materials | implemented | pass | clean virtualenv | docs/licensing.md; sbom.cdx.json; backend/tests/test_acceptance.py::test_no_pm4py_dependency | Licence strings as declared by packages; no legal review |
| R-124 | licence | core | r4pm evaluated: licence, algorithms, transitive dependencies | implemented | pass | local | docs/licensing.md | Its bundled Rust dependency list was not reviewed line by line |
| R-201 | P1 | critical | Automatic model discovery without PM4Py: sequences, branches, parallel, loops, optional steps, multiple valid paths | implemented | pass | unit + synthetic | backend/tests/test_acceptance.py::test_discovery_recovers_known_structures; scripts/evaluate.py (35/35 structures) | Clean synthetic logs; on the public log precision is 0.55 at noise 0 |
| R-202 | P1 | core | Discovered models validated against independently prepared logs and expected structures | implemented | pass | synthetic | hand-written logs in the test; hand-written trees and an independent oracle in scripts/evaluate.py | Same author wrote the oracle and the product |
| R-203 | P1 | core | Unsupported structures documented | implemented | pass | document review | backend/flowmind/ptree.py docstring; docs/evaluation-report.md |  |
| R-204 | P1 | critical | PM4Py prohibition kept; imported dependency licences audited | implemented | pass | clean virtualenv | backend/tests/test_acceptance.py::test_no_pm4py_dependency; docs/licensing.md | r4pm is now a required dependency; its bundled Rust dependency list was not reviewed line by line |
| R-211 | P2 | critical | Conformance against reviewed models with branches, loops, optional and parallel steps | implemented | pass | unit + synthetic | backend/tests/test_acceptance.py::test_tree_conformance_hand_prepared_expectations | Each activity may appear once in a model |
| R-212 | P2 | core | Detect missing mandatory, unexpected, mis-ordered and repeated activities; recognise valid alternative paths | partial | pass | unit + synthetic | same test; evaluation: verdict 1276/1276, deviation kind 948/1090 | Deviation kind is right for 87.0% of labelled synthetic cases, not all |
| R-213 | P2 | core | Incomplete traces and data-quality ambiguities handled in conformance | partial | pass | unit | conformance reports excluded incomplete and quarantined counts | Incomplete cases are excluded and listed, not checked as valid prefixes |
| R-214 | P2 | core | Fitness and precision calculated and explained | implemented | pass | unit | conformance log_fitness and precision (r4pm); per-path alignment view |  |
| R-215 | P2 | core | Independently specified expected results; fixtures cross-checked against r4pm | implemented | pass | unit | backend/tests/test_acceptance.py::test_alignment_against_hand_prepared_expectations; test_tree_conformance_hand_prepared_expectations | For tree models r4pm is the engine, so the hand-prepared expectations are the only independent check |
| R-216 | P2 | critical | Missing log evidence kept distinct from confirmed noncompliance | implemented | pass | unit + browser | deviation type required_step_not_logged plus reviewer findings |  |
| R-221 | P3 | core | Interpret natural-language business objectives | partial | pass | offline + mocked | agent.classify; backend/tests/test_security_agent.py::test_planner_adapts_to_objective_and_to_what_it_finds | Offline it is keyword matching into five intents; real language understanding needs the model planner, which is unverified live |
| R-222 | P3 | critical | Agents choose tools and decompose the investigation from the question, evidence and intermediate results | partial | pass | offline + mocked | same test; backend/tests/test_security_agent.py::test_model_planner_chooses_tools_and_numbers_stay_deterministic | Offline planner is a fixed rule policy written by the author |
| R-223 | P3 | core | Generate and test competing hypotheses; investigate alternative explanations | partial | pass | offline | backend/tests/test_security_agent.py::test_planted_cohort_effect_is_found_as_a_competing_explanation | Five fixed hypothesis kinds with fixed thresholds |
| R-224 | P3 | core | Request more evidence when conclusions are uncertain | implemented | pass | offline | backend/tests/test_security_agent.py::test_uncertain_evidence_produces_requests_not_recommendations |  |
| R-226 | P3 | core | Propose feasible interventions; run and compare simulations | partial | pass | offline | backend/tests/test_security_agent.py::test_planner_adapts_to_objective_and_to_what_it_finds | Only the two approved policy kinds |
| R-227 | P3 | critical | Independently validate numerical recommendations; numbers deterministic or seeded | partial | pass | offline + mocked | backend/tests/test_security_agent.py::test_model_planner_is_fenced | Validation is a second implementation by the same author |
| R-228 | P3 | core | Hugging Face primary, Groq and Ollama optional, strict offline preserved | implemented | not run | mocked + offline | backend/tests/test_security_agent.py::test_investigation_api_offline_and_permissions; test_provider_outage_falls_back_to_rules | Groq and Ollama request shapes never exercised |
| R-229 | P3 | critical | A complete adaptive investigation run with an actual provider | missing | not run | — | — | No provider credentials in this environment. Genuine model-driven agentic behaviour is therefore unverified |
| R-230 | P3 | enhancement | No forced one-call-per-role; fewer calls when equally verified | implemented | not run | mocked | 4 model calls for 6 tool steps in the scripted test; call budget enforced |  |
| R-241 | P4 | core | Side-by-side observed and simulated process maps | implemented | pass | browser | backend/tests/test_browser.py::test_investigation_maps_boxplot_case_table_and_model_views |  |
| R-242 | P4 | core | Synchronised box plots or equivalent | implemented | pass | browser | same test |  |
| R-243 | P4 | core | Per-case investigation table | implemented | pass | browser | same test |  |
| R-244 | P4 | core | Interactive process variants | implemented | pass | browser | backend/tests/test_browser.py::test_map_selection_trace_and_graph_data_agreement |  |
| R-245 | P4 | core | Alignment deviation visualisation | implemented | pass | browser | Conformance page alignment list; screenshots | A move-by-move list, not a graphical overlay on the model |
| R-246 | P4 | core | Process model version history | implemented | pass | browser + API | backend/tests/test_security_agent.py::test_run_result_carries_discovered_model_boxplot_and_modelled_edges; browser model-views test |  |
| R-247 | P4 | core | Scenario comparison and assumption editing | implemented | not run | — | pages.tsx ScenarioCompare | Assumption editing is tested; the comparison table has no automated or witnessed check |
| R-248 | P4 | core | Evidence-linked drilldowns | implemented | pass | browser | case table to trace; Ask evidence links |  |
| R-249 | P4 | core | Genuine agent activity visualisation | implemented | pass | browser | Investigate page renders steps stored by the server; step count equals the API's | Polled every 0.5 s rather than streamed |
| R-250 | P4 | core | Projection-versus-observation monitoring | implemented | pass | browser + API | backend/tests/test_browser.py::test_editable_assumption_runs_live_and_changes_result | One comparison at a time; no trend over several periods |
| R-251 | P4 | core | Six themes, light/dark, contrast, density and motion preserved | implemented | pass | browser | backend/tests/test_browser.py::test_six_presets_light_dark_contrast_and_state_preserved | Contrast audit not repeated on the new Investigate page |
| R-261 | P5 | critical | Expiring and revocable tokens | implemented | pass | API | backend/tests/test_security_agent.py::test_expired_and_revoked_tokens; test_member_removal_revokes_access | Tokens still live in browser sessionStorage |
| R-262 | P5 | core | Authentication rate limiting | implemented | pass | API | backend/tests/test_security_agent.py::test_auth_rate_limit_and_demo_rate_limit | In-memory, per process, per client address; post-audit fix not re-audited |
| R-263 | P5 | core | Public demo resource limits | implemented | pass | API | backend/tests/test_security_agent.py::test_demo_resource_ceilings | Post-audit fix not re-audited |
| R-264 | P5 | critical | Workspace and tenant isolation | implemented | pass | API | backend/tests/test_security_agent.py::test_every_workspace_route_refuses_another_tenant |  |
| R-265 | P5 | core | Role-based access | implemented | pass | API | test_api.py role tests; member-removal test |  |
| R-266 | P5 | core | Audit logging | implemented | pass | API | backend/tests/test_security_agent.py::test_audit_log_records_changes_exports_and_refusals | Ordinary reads are not logged; no tamper protection |
| R-267 | P5 | core | Safe event-log ingestion | implemented | pass | API | test_api.py::test_upload_limits_and_malicious_files |  |
| R-268 | P5 | core | Permission-controlled evidence access and exports | implemented | pass | API | role and presenter tests |  |
| R-269 | P5 | enhancement | Enterprise identity / single sign-on evaluated separately | implemented | pass | document review | docs/sso-evaluation.md | Evaluation only; nothing built |
| R-271 | P6 | critical | Original fixture preserved: 100 / 20 / 120 / 960 / 480 / 240 | implemented | pass | synthetic | backend/tests/test_acceptance.py::test_counts; test_simulation_half; test_changed_assumption_changes_outcome |  |
| R-272 | P6 | core | Harder synthetic datasets: branches, loops, parallel, missing events, timestamp ambiguity, varied distributions | implemented | pass | synthetic | scripts/evaluate.py |  |
| R-273 | P6 | core | Independently generated ground truth; unseen fixtures | partial | pass | synthetic | hand-written trees, separate sampler and oracle, held-out traces | Independent of the engine's code, but written by the same author in the same session |
| R-274 | P6 | core | Evaluation on a documented public dataset where accessible and licensed | implemented | pass | public log | docs/evaluation-report.md | Licence terms not read in full; the file is not redistributed |
| R-275 | P6 | core | Deterministic analysis, simple baseline and agentic investigation compared on identical inputs | partial | pass | offline | scripts/evaluate.py recommendations() | The agentic arm used the offline rule planner only; no model-planner arm |
| R-276 | P6 | core | Measured: discovery, variants, conformance, rework, recommendation accuracy, simulation error, time, tokens and cost | partial | not run | offline | docs/verification/evaluation_raw.json | Tokens and cost are zero because no provider was called |
| R-277 | P6 | core | No tautological benchmark; no causal or financial claims | partial | not run | document review | docs/evaluation-report.md | Scenario designs and planner rules share an author; stated in the report |
| R-281 | P7 | core | Linux clean installation | implemented | pass | fresh virtualenv | docs/verification/clean_install_no_credentials.log |  |
| R-282 | P7 | core | Windows and PowerShell | partial | blocked | — | scripts/setup.ps1; push_to_github.bat | No Windows machine |
| R-283 | P7 | core | Docker deployment | implemented | blocked | — | Dockerfile; docker-compose.yml | Docker daemon unavailable |
| R-284 | P7 | core | PostgreSQL | partial | blocked | — | .env.example | No PostgreSQL server available |
| R-285 | P7 | core | CI workflow | implemented | not run | — | .github/workflows/ci.yml | Runs only once pushed to GitHub |
| R-286 | P7 | critical | Live Hugging Face API | missing | not run | — | — | No credentials |
| R-287 | P7 | enhancement | Groq and Ollama, if configured | implemented | not run | — | — | Not configured |
| R-291 | P8 | core | Register reconciled with the master prompt; denominator changes reported | partial | pass | document review | this file, section 'Audit trail' |  |
| R-292 | P8 | critical | Fresh-context audit against the master prompt, images, source and artifacts | implemented | pass | — | AUDIT_REPORT.md | AI reviewer in a fresh context, same model family; not a human or third party |
| R-293 | P8 | core | PM4Py comparison test replacement documented and its substitute verified | implemented | pass | unit | backend/tests/test_acceptance.py::test_alignment_against_hand_prepared_expectations; test_no_pm4py_dependency |  |
| R-294 | P8 | core | GitHub upload scripts | implemented | not run | — | push_to_github.sh; push_to_github.bat; GITHUB_UPLOAD.md | Shell script syntax-checked; neither script was run against GitHub |
| A-01 | 8 | core | Lockfiles for both back end and front end | implemented | pass | clean virtualenv | backend/requirements.lock; frontend/package-lock.json; clean install from the lockfile | Added after the audit; pip freeze of the clean environment, without hashes |
| A-02 | P8 | core | Updated COMPLETION_REPORT.md for the advanced brief | implemented | pass | document review | COMPLETION_REPORT.md | Written after the audit, so the audit did not review it |
| A-03 | 10 | core | Never conceal failing or flaky tests; reproducible suite | partial | pass | Linux | pytest_full_run1-3.log | An intermittent browser failure existed and was not disclosed until the audit found it. Fixed; three consecutive full runs pass. Earlier runs in this project were single runs |
| A-04 | P8 | core | Deliver the updated repository ZIP | implemented | not run | — | FLOWMIND.zip | Built after the audit; nobody has opened and compared it independently |
