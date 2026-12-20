#!/usr/bin/env bash
# Linux/macOS: install, build and start FLOWMIND on http://127.0.0.1:8000 (offline, no credentials).
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip install -q -e "backend[dev]" "r4pm>=0.7"
(cd frontend && npm ci --no-audit --no-fund && npm run build)
cd backend && exec ../.venv/bin/uvicorn flowmind.api:app --port 8000
