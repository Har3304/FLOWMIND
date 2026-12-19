# Requirements matrix

Self-audited on 19 December 2026 against commit `0102df6`. **This register was written after implementation, not frozen before it** (see R-120). Statuses: implementation = implemented / partial / missing; verification = pass / fail / not run / blocked. A mock never counts as live verification (R-084).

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
| R-027 | 3 | core | Discover process models (e.g. inductive miner) | missing | not run | — | docs/licensing.md | Dropped with PM4Py; r4pm offers it but is not integrated |
| R-028 | 3 | critical | Variant frequency, waiting times, rework | implemented | pass | unit | backend/tests/test_acceptance.py::test_counts |  |
| R-029 | 3 | critical | Conformance against a reviewed model | implemented | pass | unit + r4pm cross-check | backend/tests/test_acceptance.py::test_alignment_against_hand_prepared_expectations; test_conformance_omitted_and_out_of_order | Model class limited to a sequence with optional steps |
| R-030 | 3 | core | Simulate queues separately | implemented | pass | unit | backend/tests/test_acceptance.py::test_queue_sim_paired_seeded_and_bounded | Calibration unvalidated; reviewer count is an assumption; no warm-up |
| R-031 | 3 | core | Versioned relational model and migrations | implemented | pass | local | .backend/alembic/versions/0001_schema_v1.py; applied at every test start | One migration; downgrade never run |
| R-032 | 3 | core | Keys, units, required fields, validity intervals, source of derived values specified | implemented | pass | document review | docs/data-contracts.md |  |
| R-033 | 3 | critical | Ingestion preview, corrections, duplicates, rejected-row reasons, provenance, reversible reprocessing | implemented | pass | API | backend/tests/test_api.py::test_correction_creates_revertible_version_and_originals_stay_untouched |  |
| R-034 | 3 | core | Originals stored separately from transformations | implemented | pass | API | same test (byte-for-byte check) |  |
| R-035 | 3 | critical | Typed boundary: observed / calculated / suggestion / decision | implemented | pass | API | backend/tests/test_api.py::test_surface_import_to_report (validation label audit) |  |
| R-036 | 3 | core | Quantities calculated in code; rounding only at presentation | implemented | pass | unit | backend/tests/test_acceptance.py::test_counts |  |
| R-040 | 4 | core | Roles with typed inputs, tool permissions, output schemas, stop conditions, shared run ID | partial | pass | API | runs.ROLES; backend/tests/test_api.py::test_surface_import_to_report | Tool permissions are declared, not enforced; step outputs have no formal schema validation |
| R-041 | 4 | core | Deterministic checks and arithmetic; model calls only where useful; one call rather than a swarm | implemented | pass | mocked provider | backend/tests/test_api.py::test_assisted_run_uses_one_model_call_and_rejects_unsupported_numbers |  |
| R-042 | 4 | core | Sample trace: decision, tool, parameters, result, evidence, duration, cost; no hidden reasoning | implemented | pass | offline | docs/verification/sample_trace.json |  |
| R-043 | 4 | critical | No labour-cost or causal-savings claim; no employee scoring; incomplete cases visible | implemented | pass | unit + browser | backend/tests/test_acceptance.py::test_incomplete_visible_but_excluded; brief text asserted in backend/tests/test_api.py::test_surface_import_to_report | Resource aliases are shown per event, never aggregated |
| R-044 | 4 | critical | Offline, assisted and bounded-automation modes; unavailable functions stated | implemented | pass | API + browser | backend/tests/test_api.py::test_modes |  |
| R-045 | 4 | core | Mode switch preserves validated work and rechecks pending actions | implemented | pass | API | backend/tests/test_api.py::test_modes |  |
| R-046 | 4 | critical | Approval bound to input hash, action, reviewer, expiry; invalidated when data changes | implemented | pass | API | backend/tests/test_api.py::test_approval_bound_to_input_and_invalidated_by_data_change; test_approval_expiry_and_separation_of_duties |  |
| R-047 | 4 | core | Seven agent roles named in the 19 Dec instruction | implemented | pass | API | backend/tests/test_api.py::test_surface_import_to_report (7 steps, 7 traces) | Roles are deterministic functions, not autonomous agents |
| R-048 | 4 | enhancement | Model used for ambiguous requirements, investigation planning, evidence-backed recommendations | partial | pass | mocked provider | runs.s_optimise | Only one short explanation per run; mapping and planning are rule-based |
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
| R-066 | 5 | core | Keyboard use, visible focus, non-colour cues, chart data tables, 4.5:1 text, touch targets | implemented | pass | browser | backend/tests/test_browser.py::test_keyboard_focus_presenter_ask_and_states; DOM contrast audit in theme_matrix | Target check is 30 px minimum height; no screen-reader test |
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
| R-084 | 7 | core | Live provider call verified | implemented | not run | — | — | No credentials supplied; live behaviour untested |
| R-085 | 7 | core | Typed API contracts: intake, validation, execution, progress, cancellation, review, replay, export | implemented | pass | API | docs/openapi.json (39 operations); test_api.py |  |
| R-086 | 7 | critical | Durable run ID, event stream with reconnect and sequence de-duplication, checkpoints | implemented | pass | API + browser | backend/tests/test_api.py::test_step_mode_cancel_resume_and_event_dedup |  |
| R-087 | 7 | core | Idempotency keys, transactions, interrupted-write handling | implemented | pass | API | backend/tests/test_api.py::test_real_input_path_and_changed_input; resume test | Cancel is honoured between steps, not inside one |
| R-088 | 7 | critical | Tenant and role permissions on every endpoint, job, file and export | implemented | pass | API | backend/tests/test_api.py::test_guessing_ids_and_tenant_isolation; test_roles_and_presenter_redaction | Route coverage is by sampled paths, not an exhaustive sweep of all 39 |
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
| R-110 | 9 | core | Reference 1: graph, counts, delay shading, variant frequency, synchronised trace | implemented | pass | browser | backend/tests/test_browser.py::test_map_selection_trace_and_graph_data_agreement | No Start/End nodes, no zoom control, no 'why waiting' narrative card |
| R-111 | 9 | core | Reference 2: matched distributions, editable assumptions, scenario results, map comparison, sample-case table | partial | pass | browser | pages.tsx Decision | No before/after process-map comparison, no box plot, no per-case drilldown table in the lab |
| R-112 | 9 | core | Reference 3: reviewed model, trace comparison, deviations, data-quality flags, theme studio | implemented | pass | browser | backend/tests/test_browser.py::test_responsive_no_overflow_and_touch_targets (conformance) | Data-quality flags are on the Import page, not beside each trace |
| R-113 | 9 | core | Themes and accessibility applied on all pages | implemented | pass | browser | theme matrix measured on the Process map page; responsive test on six pages | Contrast audit ran on one page per variant |
| R-114 | 9 | critical | No static reference image as a screen; no fabricated dashboard values | implemented | pass | browser | backend/tests/test_browser.py::test_first_viewport_labels_match_api |  |
| R-120 | 10 | core | Requirements register frozen before implementation | partial | fail | — | this file | Written after implementation, on 19 Dec; not frozen beforehand |
| R-121 | 10 | core | Raw verification outputs with command, time, exit code, versions, commit | implemented | pass | Linux | docs/verification/*.log |  |
| R-122 | 10 | core | Independent fresh-context verification | missing | not run | — | — | This report is self-audited |
| R-123 | licence | critical | PM4Py removed; dependency licences documented; software bill of materials | implemented | pass | clean virtualenv | docs/licensing.md; sbom.cdx.json; backend/tests/test_acceptance.py::test_no_pm4py_dependency | Licence strings as declared by packages; no legal review |
| R-124 | licence | core | r4pm evaluated: licence, algorithms, transitive dependencies | implemented | pass | local | docs/licensing.md | Its bundled Rust dependency list was not reviewed line by line |

## Not applicable (enumerated, outside the denominator)

| ID | § | Requirement | Reason |
|---|---|---|---|
| R-091 | 7 | OMNI runtime adapter | No OMNI runtime exists in this environment; the brief makes it conditional on availability |

## Counts

| Level | N | Implemented (I) | Verified (V) | Partial | Missing | Failed | Blocked | Not run |
|---|---|---|---|---|---|---|---|---|
| all | 90 | 79 | 74 | 8 | 3 | 1 | 3 | 7 |
| critical | 21 | 21 | 21 | 0 | 0 | 0 | 0 | 0 |
| core | 64 | 56 | 52 | 5 | 3 | 1 | 2 | 6 |
| enhancement | 5 | 2 | 1 | 3 | 0 | 0 | 1 | 1 |
