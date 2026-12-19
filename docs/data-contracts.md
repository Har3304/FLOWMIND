# Data contracts (schema version 1, migration `0001`)

Timestamps are stored in UTC. Durations are hours as floats, computed in code and rounded only when displayed. IDs are random 128-bit hex unless stated.

| Table | Key | Required fields | Notes |
|---|---|---|---|
| workspaces | id | name, kind (demo/standard), mode, secret | `secret` keys the pseudonyms; never returned |
| users / memberships | id / (user, workspace) | token_hash, role | tokens stored as SHA-256; roles viewer, presenter, analyst, reviewer, admin |
| source_files | id | sha256, stored_path, kind | **Original**, byte for byte; never modified |
| datasets | id | source_file_id, period, active_version_id | period: baseline or followup |
| dataset_versions | id; unique (dataset, version_no) | mapping, corrections, content_hash, stats | **Transformation**; `valid_from`/`valid_to` give the interval it was active |
| events | pk; index (version, case, seq) | event_id, case_alias, activity, lifecycle, ts_utc, tz, row_no | `event_id` = source ID or SHA-256 of (case, activity, lifecycle, time, resource); `row_no` is provenance into the original |
| row_issues | pk | row_no, disposition, reason | rejected / duplicate / quarantined, with reason code |
| reviewed_models | id | version_no, spec, reviewed_by | one active per workspace |
| runs / run_steps / run_events | id / (run, name) / (run, seq) | input_hash, status | steps are checkpoints; events are the ordered stream |
| actions / approvals | id | kind, payload, diff, input_hash / reviewer, input_hash, expires_at | approval is valid only while the hash matches and before expiry |
| scenarios | id | name, version_no, policy | versioned assumptions |
| projection_records | id | run_id, both version IDs, comparison, confounders | projection versus later observation |
| review_entries | pk | kind, actor, note | append-only human decisions |
| idempotency | (key, user, workspace, endpoint) | response | replays return the stored response |

## Derived values and their source
| Value | Kind | Formula |
|---|---|---|
| completed case | observed | last completion event is an end activity |
| variant count, edge count, activity events | observed | counts over completed cases |
| affected share | calculated | cases with >1 completion of the focus step ÷ completed cases |
| extra case-hours | calculated | Σ over affected cases of (last − first completion of the focus step). Elapsed time, not labour |
| edge wait | calculated | completion[b] − completion[a]; start events are stored but not yet used to split waiting from working time |
| loop edge | calculated | target's typical position ≤ source's |
| fitness | calculated | 1 − alignment cost ÷ (trace length + required steps) |
| modelled figures | estimated | policy applied per affected case; interval = case bootstrap |
| projection error | calculated | observed − projected extra hours per affected case |

## Mapping contract
`case`, `activity`, `timestamp` required. Optional: `lifecycle` (+ `lifecycle_map`), `timezone_column`, `default_timezone`, `resource` (stored only as a keyed alias), `event_id`, `sequence`, `end_activities`, `attributes`. Reject reasons: `missing_required:*`, `timestamp_unparseable`, `timestamp_out_of_range`, `timezone_unknown`, `local_time_ambiguous_dst`, `local_time_nonexistent_dst`, `lifecycle_unknown`, `malformed_row`, `duplicate_exact`, `duplicate_id_conflict`, `ambiguous_tie`, `dropped_by_correction`.
