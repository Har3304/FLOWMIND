# FLOWMIND status — 19 December 2026, commit 0102df6 (+ documentation commit)

**Readiness: demo-ready for an offline, synthetic-data demonstration on Linux. Not a pilot candidate.** Details and evidence: `COMPLETION_REPORT.md`.

## Done
Ingestion (CSV, XES, read-only SQLite), in-house discovery and alignment conformance (PM4Py removed), policy and queue simulation, projection records, approvals bound to input, three modes, seven-role runs with checkpoints and event stream, provider adapter, FastAPI with tenant and role checks, React app with seven sections, Ask panel, presenter view, six-preset appearance studio, exports, benchmark, licence audit and bill of materials.

## Open risks (highest first)
1. Authentication is prototype-grade (bearer tokens, no expiry, no rate limit on the public demo endpoint).
2. Never run: Windows, Docker image, CI workflow, PostgreSQL, any live model call.
3. Conformance model class is narrow; process-model discovery is missing.
4. Self-audited; no independent verification. Requirements register was written after the build.
5. FLOWMIND's own licence is undecided.

## Resume
```
python3 -m venv .venv && .venv/bin/pip install -e "backend[dev]" "r4pm>=0.7"
(cd frontend && npm ci && npm run test && npm run build)
(cd backend && ../.venv/bin/python -m pytest -q)        # expect 51 passed (browser tests need Chrome)
(cd backend && ../.venv/bin/uvicorn flowmind.api:app --port 8000)
```
Reset the demo: Settings → Reset demo, or `POST /api/ws/{id}/demo/reset`. Benchmark: `python scripts/benchmark.py`.

**Continuation prompt:** "In the FLOWMIND repository, run `docker compose up --build` and `scripts/setup.ps1` on Windows 11; record results in docs/verification/, fix what fails, and update R-082 and R-101 in docs/REQUIREMENTS_MATRIX.md. Then run one bounded live Hugging Face call with a supplied key and update R-084."
