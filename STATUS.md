# FLOWMIND status — interim checkpoint, 19 December 2026

**Verdict: incomplete.** A tested offline domain core exists. There is no API server, database wiring, web UI, theme studio or agent layer yet.

## Works and was run (Linux, Python 3.13, no credentials, no network)
- `backend/flowmind/ingest.py` — CSV, XES and read-only SQLite parsing; mapping; time-zone normalisation; duplicate, rejected-row and ambiguous-tie handling; reversible corrections.
- `backend/flowmind/engine.py` — PM4Py directly-follows graph, variants, inductive-miner tree, alignment conformance; rework, waits, cohort mix; independent recount.
- `backend/flowmind/sim.py` — approved policy simulation (estimates only), bootstrap interval, projection versus follow-up period.
- `backend/flowmind/cli.py` — `python -m flowmind.cli demo` runs the 100-order fixture through the same code as real files.
- `backend/tests/test_acceptance.py` — 19 tests, 19 passed (`docs/verification/pytest.txt`). Fixture output: `docs/verification/demo_cli.txt`.

## Research folded in (19 Dec 2026)
- `docs/competition.md` (vendor evidence, overlap, six hypotheses, comparison protocol), `docs/licensing.md`, `docs/limitations.md`, `docs/providers.md`.
- Code: PM4Py-free miner path (`FLOWMIND_MINER=builtin`), tie-stability test; this exposed and fixed a row-order-dependent content hash.
- Not acted on: licence choice (owner's decision), r4pm evaluation, provider adapter, persistence of the projection record.

## Written but not exercised
- `models.py`, `db.py`, `config.py`, `security.py` (relational model and helpers): imported by nothing yet, no migrations, no tests.

## Not started
FastAPI endpoints, permissions and tenant isolation, runs/streaming/checkpoints, approvals, modes, model-provider adapters, Ask panel, exports, React UI, appearance studio, browser tests, benchmark versus frequency-only baseline, Docker/CI, requirements matrix, completion report. Windows untested.

## Known limits
- PM4Py is AGPL-3.0; see docs/licensing.md. Conformance still requires it.
- PostgreSQL path is untested. Queue simulation is not written.
- Default loop activity is the repeated step latest in the flow; pass `focus_activity` to choose another.

## Resume
```
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]" && pytest -q && python -m flowmind.cli demo
```
Next step: FastAPI app over `models.py` (workspaces, token auth, import preview, datasets, runs) with a permission test proving a guessed run ID returns 404.
