# Competition — evidence reviewed 19 December 2026

Everything about other products here comes from vendor documentation or vendor marketing. These are product descriptions, not independent evaluations. **No hands-on test of any competitor was performed.** "Not found in reviewed pages" means only that; it never means the product lacks the capability.

Access notes: the two reference pages in the brief were fetched directly on 19 Dec 2026 (the Microsoft page from a stored copy retrieved 31 Oct 2026). The Celonis simulation overview and scenario pages and the Microsoft "run a simulation" results page could not be fetched in full and are **unverified**. Several Celonis rows rest on documentation navigation or search extracts and should be re-read before quoting. Celonis documentation pages showed no date.

## 1. Public vendor evidence

### Celonis
| Capability | Documented | Status / limits | Source |
|---|---|---|---|
| Event-log mapping | Activity table needs case ID, activity, timestamp; sorting column optional; end-timestamp column exists | CSV upload, XES, time zones, duplicates, rejected-row reporting: not found in reviewed pages | https://docs.celonis.com/en/activity-table-sorting.html |
| Same-timestamp ties | Without a sorting column the process graph is described as undefined and variants can change between reloads; remedy is a user-supplied sorting column | Quarantine of tied cases: not found in reviewed pages | same page |
| Process map, variants | Interactive map from event logs, variants, "happy path", benchmarking | Reference blog dated 11 May 2023; marketing | https://www.celonis.com/blog/how-process-mining-modernizes-process-discovery |
| Rework / loops | Loop index function in PQL; rework removal used as a simulation example | A named rework-rate definition: not found in reviewed pages | https://docs.celonis.com/en/process-index.html |
| Conformance | Share of cases following the desired process; skipped, slow and out-of-order steps (blog). Process Adherence Manager with target model and deviations (navigation) | "Missing from log" versus "verified noncompliance": not found in reviewed pages | blog above |
| Simulation | Scenarios can change branching probabilities, processing times, incoming cases, resources | Overview pages unverified. Intervals, replications, labelling of outputs as estimates, licence tier: not found in reviewed pages | https://docs.celonis.com/en/editing-a-simulation-scenario.html |
| AI scenario design | Natural-language scenario design with predicted KPI impact and "confidence indicators" | Announced as co-innovation, not documented as generally available | https://www.celonis.com/news/article/from-insight-to-impact-operationalizing-ai-with-process-intelligence-at-celonis-garage |
| Projection versus later observation | "KPI Snapshots (Private preview)" appears in navigation | Content not reviewed. A projection-to-observation record with error: not found in reviewed pages | — |
| Governance | Activity History audit-trail component | Sign-off bound to data version and expiry: not found in reviewed pages | https://docs.celonis.com/en/configuring-an-activity-history-log.html |
| Deployment | Cloud platform; free plan with restricted data volume | Offline option: not found in reviewed pages | https://www.celonis.com/faqs |

### Microsoft Power Automate Process Mining (including the desktop app)
| Capability | Documented | Status / limits | Source |
|---|---|---|---|
| Overview | Process visualisation, KPIs, root cause, bottlenecks, noncompliance | Last updated 1 Sep 2026 | https://learn.microsoft.com/en-us/power-automate/process-mining-overview |
| Event-log mapping | Case ID, activity, start timestamp mandatory; end timestamp, resource, attributes; Text/CSV via Power Query | XES, time zones, duplicates, rejected-row reporting: not found in reviewed pages | https://learn.microsoft.com/en-us/power-automate/process-mining-transform |
| Process map | Four metric layers: performance, frequency, finance, rework; edge statistics | Available | https://learn.microsoft.com/en-us/power-automate/minit/edge-statistics |
| Rework / loops | Self-loop, loop, loop inflow/outflow, rework count; self-loop, loop and rework case percentages | Documented in detail | https://learn.microsoft.com/en-us/power-automate/minit/rework-metrics |
| Variants | Variants by frequency and by time; select to filter map and KPIs | Some visuals marked Premium | https://learn.microsoft.com/en-us/power-automate/process-mining-visualize |
| Conformance | Compare a view against a BPMN diagram or another period | Deviation typing and "missing from log" versus "verified noncompliance": not found in reviewed pages. Last updated 18 Jul 2023 | https://learn.microsoft.com/en-us/power-automate/minit/process-compare-compliance |
| Simulation | Scenario over an existing model: activity duration change, next-activity probability and waiting time, resources, schedules, arrivals, warm-up exclusions; states that modifications do not change process data | Desktop app. Results page unverified. Intervals, replications, output labelling: not found in reviewed pages. Last updated 20 Mar 2025 | https://learn.microsoft.com/en-us/power-automate/minit/process-mining-simulations-scenario |
| Copilot | Answers over top activities, edges and variants | Preview; not available in web reports | https://learn.microsoft.com/en-ie/power-automate/process-mining-copilot-in-process-analytics |
| Licensing | 90-day trial with 100 MB per process; Premium adds 50 MB per licence; add-on adds 100 GB; needs a Power Platform environment with Dataverse | Offline, licence-free mode: not found in reviewed pages | https://learn.microsoft.com/en-us/power-automate/process-advisor-overview |

Other vendors (context only): UiPath documents conformance checking and process simulation (https://docs.uipath.com/process-mining/automation-cloud/latest/user-guide/conformance-checking). IBM, SAP Signavio and Apromore were not verified against official pages.

## 2. Observed features (hands-on)
None.

## 3. Overlap
Import and mapping, process maps, variant drill-down, rework metrics, conformance against a reference model, what-if simulation of a loop and natural-language assistants are all documented by one or both vendors. Microsoft's scenario settings can directly express "halve the waiting time on the loop edge". **FLOWMIND does not claim novelty for any of these.**

## 4. Proposed differentiators (hypotheses, not results)
| # | Workflow difference | Vendor documentation found covering it | FLOWMIND state (tested on FLOWMIND only) |
|---|---|---|---|
| D1 | Every number labelled observed / calculated / estimated / human decision | Microsoft separates scenario changes from process data; per-number labels not found in reviewed pages | Built; the validator audits labels on every run (`test_surface_import_to_report`) |
| D2 | Stored projection-versus-later-observation record with error | Microsoft compares observed periods; a link to a prior projection not found in reviewed pages | Built and persisted (`test_projection_versus_observation_record`) |
| D3 | Approval bound to input hash, action, reviewer, expiry; invalidated on data change | Not found in reviewed pages | Built (`test_approval_bound_to_input_and_invalidated_by_data_change`) |
| D4 | Fully offline, no account, no copyleft dependency | Both vendors document cloud or licence prerequisites | Built; clean install with no credentials passes; PM4Py removed |
| D5 | Quarantine ambiguous timestamp ties | Celonis documents the problem and a sorting-column remedy; quarantine not found in reviewed pages | Built (`test_tied_cases_quarantined_and_counts_stable_across_reloads`) |
| D6 | Never present elapsed case-hours as labour cost | Microsoft simulation computes resource cost from duration and cost per hour; treatment of waiting time not documented | Built: no cost field exists; the brief states what is not claimed |

A difference counts only if a buyer can reproduce it on both tools. If a competitor matches a step, it becomes overlap and the claim is removed. **None of D1–D6 has been compared against a competitor.**

## 5. Reproducible comparison test
Files: `python -m flowmind.cli generate orders.csv` (seed 20261219): 100 completed orders, Receive order → Verify → Approve → Fulfill → Close; 20 repeat Verify → Approve once, second approval 48 h after the first.
1. Import the CSV with the network disabled. Record mappings needed, warnings, any account or licence required.
2. Give 5 non-loop cases the same timestamp for Approve and Fulfill; import twice with rows shuffled. Record variant counts each time and whether the 5 cases are flagged.
3. Record rework figures and their definitions. Expected: 20 cases (20%), 120 Approve events, 960 extra case-hours.
4. Select the loop variant, open its 20 cases, export the list.
5. Scenario: halve the loop wait, keep Approve. Record whether 480 case-hours (or equivalent) is shown, whether it is labelled an estimate, whether an interval is shown, and whether a currency figure appears when a cost rate is set.
6. Export. For each number, record whether its provenance is stated.
7. Load a later period (`generate_orders_csv(seed=99, extra_hours=30)`). Record whether the tool links the earlier projection (24 h per affected case) to the observation (30 h) and stores the error.
8. Approve the scenario, append one event, refresh. Record whether the approval is invalidated.

## 6. Benchmark results
None for competitors. On FLOWMIND alone, all eight protocol steps are covered by automated tests on synthetic data (see `docs/REQUIREMENTS_MATRIX.md`). The synthetic benchmark against a frequency-only baseline is in `docs/benchmark-report.md`; it is not a competitor comparison.

No superiority, demand, ROI, usage or testimonial claim is made.
