# Threat model (prototype scope)

| Threat | Control | Evidence | Residual risk |
|---|---|---|---|
| Reading another tenant's result by guessing an ID | Every object is fetched by ID **and** workspace; non-members get 404 on every route | `test_guessing_ids_and_tenant_isolation` | IDs are random but tokens are bearer tokens: a leaked token is full access until deleted |
| Role escalation | Role rank checked per route; proposer cannot approve own change outside demo | `test_roles_and_presenter_redaction`, `test_approval_expiry_and_separation_of_duties` | No SSO, MFA, token expiry or rotation |
| Stale approval applied to changed data | Approval bound to input hash, action kind, reviewer, expiry; rechecked on data, model and mode change | `test_approval_bound_to_input_and_invalidated_by_data_change` | Hash covers active dataset versions and model, not provider configuration |
| Malicious upload | Size and row limits, UTF-8 and NUL checks, DTD/entity refusal (defusedxml), field length cap, control characters stripped | `test_upload_limits_and_malicious_files`, `test_xes_and_entity_attack` | No antivirus scan; CSV sniffing is heuristic |
| SQL source abuse | Read-only connection, identifier allow-pattern, directory allow-list, snapshot stored instead of a live link | `test_sql_source_read_only`, `test_sql_read_only` | PostgreSQL path untested; connection URLs are not stored but pass through the API |
| Script or formula injection via imported text | React escapes all text; exports HTML-escape; CSV cells starting `= + - @` are prefixed | `test_quality_duplicates_ties_malformed_adversarial` | Brief is downloaded HTML with a restrictive CSP header only when served by the API |
| Exposure of people or cases on screen | Aliases only in every API response; presenter view strips timestamps, resources, rows server-side | `test_no_raw_identifiers_in_results`, presenter tests | Aliases are pseudonyms, not anonymisation: small cohorts can still be re-identified from attributes |
| Model output treated as fact | Typed `model_suggestion`; numbers checked against evidence; never applied automatically | `test_assisted_run_uses_one_model_call_and_rejects_unsupported_numbers` | Number check does not judge wording |
| Secret leakage | Keys only in server environment; status endpoint omits them; errors and logs pass through `redact()` | `test_provider_success_usage_and_unknown_price`, `test_log_redaction` | `.env` on disk is plain text |
| Runaway provider cost | Timeout, 2 retries, cooldown, token and cost ceilings, one call per run | `test_provider_failure_retries_cooldown_and_ceilings` | Ceilings are per process, reset on restart |
| Demo abuse | Demo workspaces capped (200) and expire after 24 h | code: `demo_session` | No rate limiting or CAPTCHA on the public demo endpoint |

**Retention.** Originals stay until the workspace is deleted. Expired demo workspaces are deleted at server start, with their rows and stored originals (`test_reset_and_missing_frontend` covers the same deletion path on reset). No encryption at rest. No audit of read access.

Not assessed: deployment hardening, TLS, backups, dependency CVE scan, penetration testing.
