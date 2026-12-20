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

Tests: 72 backend and browser tests pass on three consecutive runs; 98 theme tests pass. Requirement coverage after an independent AI audit and follow-up fixes: 122/151 implemented, 109/151 verified (the auditor's own figures: 116/151 and 103/151).

## Limitations — read before relying on it
- **No model has ever been called.** The Investigate page works offline with a rule planner; the model planner is tested with a scripted mock only. Do not describe this as proven agentic AI.
- **Untested:** Windows, Docker build, CI, PostgreSQL, the GitHub push scripts.
- **Security:** tokens expire and can be revoked, requests are limited and audited, but there is no single sign-on and limits are per process.
- **Models:** sequence, choice, parallel, loop and optional steps. Not supported: an activity appearing twice in one model, inclusive choice, data conditions. One end step is assumed unless configured.
- **Evaluation** is synthetic and by the same author; on the one public log discovery did not beat a simple baseline on fitness (`docs/evaluation-report.md`).
- **FLOWMIND has no licence yet**: the owner has not chosen one. Keep the repository private.
- Full list: `COMPLETION_REPORT.md` and `AUDIT_REPORT.md`. Continue from: `STATUS.md`. Upload: `GITHUB_UPLOAD.md`.

## Where things are
`backend/flowmind` engine, API, runs · `frontend/src` web app · `docs/` architecture, data contracts, threat model, competition, licensing, pilot plan, demo script, OpenAPI · `docs/verification/` logs, screenshots, raw results · `sbom.cdx.json`.
