# FLOWMIND — is this approval loop worth a trial change?

Operations leads see orders going through approval twice and want to know whether shortening the loop would help. FLOWMIND finds the costly path in an event log, compares like with like, simulates one approved change, and later checks the projection against what happened. Counted, calculated and estimated numbers are always labelled apart.

![Decision lab, real screenshot from the test run](docs/screenshot-decision.png)

## One-command demo
```
docker compose up --build        # then open http://localhost:8000   (not yet built by the authors — see limitations)
scripts/setup.sh                 # Linux/macOS without Docker
scripts\setup.ps1                # Windows 11 (never run by the authors)
```
Click **Open the demo**. No account, no key, no network call. Command line only: `cd backend && pip install -e . && python -m flowmind.cli demo`.

## Measured outcome (synthetic fixture, seed 20261219, Linux)
100 completed orders · 20 repeat approval (20%) · 120 approval events · 960 extra case-hours (calculated) · halving the loop wait models a 480 case-hour reduction (estimate; 95% case-bootstrap interval 312–672). Case-hours are elapsed time, not labour and not savings.

Tests at commit 0102df6: 51 backend and browser tests passed, 98 theme tests passed, lint and type checks clean. Requirement coverage: 79/90 implemented, 74/90 verified.

## Limitations — read before relying on it
- **Prototype.** Bearer-token sign-in only: no SSO, MFA, token expiry or rate limiting.
- **Untested:** Windows, Docker build, CI, PostgreSQL, any live model provider (mocked only).
- **Conformance** covers a sequence of required and optional steps. No loops, branches or parallel steps in the reviewed model; no automatic model discovery (lost when PM4Py was removed).
- **Simulation** changes one wait and holds everything else fixed. The queue view is an unvalidated sketch.
- **Benchmark** is synthetic and partly tautological (`docs/benchmark-report.md`). No competitor was tested.
- **FLOWMIND has no licence yet**: the owner has not chosen one.
- Full list: `COMPLETION_REPORT.md`. Continue from: `STATUS.md`.

## Where things are
`backend/flowmind` engine, API, runs · `frontend/src` web app · `docs/` architecture, data contracts, threat model, competition, licensing, pilot plan, demo script, OpenAPI · `docs/verification/` logs, screenshots, raw results · `sbom.cdx.json`.
