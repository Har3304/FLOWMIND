# FLOWMIND status — 20 December 2026

**Readiness: demo-ready for an offline, synthetic-data demonstration on Linux. Not a pilot candidate. Genuine model-driven agentic functionality is not claimed.** Evidence: `COMPLETION_REPORT.md`; independent check: `AUDIT_REPORT.md`.

Coverage after the audit and the fixes that followed: 122/151 implemented, 109/151 verified. The auditor's own figures were 116/151 and 103/151.

## Done
Import (CSV, XES, read-only SQLite); in-house graph, variants and rework; model discovery and tree-model conformance through r4pm (no PM4Py); policy and queue simulation; projection records; approvals bound to input; three modes; seven-step runs; adaptive investigations with an offline rule planner and a model planner; expiring, revocable tokens, rate limits, demo ceilings and an audit log; web app with eight sections, Ask panel, presenter view and a six-preset appearance studio; evaluation on hand-written ground truth and one public log; licence audit and bill of materials; GitHub push scripts.

## Open risks, highest first
1. No model provider has ever been called. The model planner is mock-tested only; the offline planner is a fixed rule policy.
2. Never executed: Windows, Docker, PostgreSQL, CI, the GitHub push scripts.
3. No single sign-on; tokens in browser session storage; in-memory rate limits.
4. One end step is assumed by default, which mislabels complete cases on real logs.
5. Evidence is synthetic and same-author; fixes made after the audit were not re-audited.
6. FLOWMIND has no licence: the owner has not chosen one.

## Resume
```
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.lock && .venv/bin/pip install -e "backend[dev]"
(cd frontend && npm ci && npm run test && npm run build)
(cd backend && ../.venv/bin/python -m pytest -q)        # expect 72 passed (browser tests need Chrome)
(cd backend && ../.venv/bin/uvicorn flowmind.api:app --port 8000)
python scripts/evaluate.py [public.xes] ; python scripts/render_matrix.py
```
Push to GitHub: see `GITHUB_UPLOAD.md`.

**Continuation prompt:** "In the FLOWMIND repository, put a Hugging Face model and key in an untracked .env (FLOWMIND_LLM_PROVIDER=huggingface), switch a workspace to assisted mode, run one investigation with planner=model, save its state and usage under docs/verification/, compare it with the rules planner on the same data, and update R-229 and R-286. Then run docker compose up --build and scripts/setup.ps1 on Windows and update R-282 and R-283."
