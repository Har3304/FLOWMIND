# Windows 11 PowerShell: install, build and start FLOWMIND on http://127.0.0.1:8000 (offline, no credentials).
# NOT YET RUN on Windows by the authors; see STATUS.md.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
python -m venv .venv
.\.venv\Scripts\pip install -q -e "backend[dev]" "r4pm>=0.7"
Push-Location frontend; npm ci --no-audit --no-fund; npm run build; Pop-Location
Set-Location backend
..\.venv\Scripts\uvicorn flowmind.api:app --port 8000
