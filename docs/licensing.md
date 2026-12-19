# Licensing and dependency audit — 19 December 2026

**FLOWMIND's own licence has not been chosen. That decision is the owner's; no LICENSE file is included.**

## Decision taken: PM4Py removed
PM4Py (AGPL-3.0-or-later since 2.7.12) is no longer imported, installed or listed anywhere. `test_no_pm4py_dependency` fails the build if an import returns. The r4pm `pm4py` extra is not installed.

- Discovery (directly-follows graph, variants, rework, waits): in-house trace scan, checked against a second Counter-based implementation on every run.
- Conformance: in-house optimal alignment by dynamic programming, exact for the supported model class (a sequence of steps, each required or optional). Validated against hand-prepared expected costs (`test_alignment_against_hand_prepared_expectations`).
- **Lost with PM4Py:** process-model discovery (inductive miner) and alignments on arbitrary Petri nets (loops, parallel branches, choices). Not replaced.

## r4pm evaluation
- Version tested: 0.7.1 (wheel from PyPI, Linux x86-64, Python 3.13).
- Licence: wheel ships LICENSE-MIT and LICENSE-APACHE (dual, at your option); the metadata `License` field is empty, so automated scanners report it as unknown.
- Transitive Python dependencies: none required. Optional extras `pm4py`, `polars`, `progress`, `test` are **not** installed. It is a compiled Rust extension; the wheel includes its own Rust dependency SBOM (`r4pm-0.7.1.dist-info/sboms/`), **not reviewed line by line here**.
- Capabilities observed: A* alignments on an accepting Petri net passed as JSON, fitness, precision, inductive-miner and Alpha+++ discovery bindings (seen in its binding list; only alignments were exercised).
- Result: on the fixture variants and hand-made cases, r4pm alignment costs equal the in-house costs. It is used as an **optional cross-check** (`pip install r4pm`); each run reports whether the cross-check ran and agreed. Optimal alignments are not unique, so the in-house engine with fixed tie-breaking produces the explanations.
- Suitable as the route to general Petri-net conformance and model discovery later; that integration is not built.

## Python runtime dependencies (32 packages; copyleft found: 0)

| Package | Version | Licence |
|---|---|---|
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0; Mozilla Public License 2.0 (MPL 2.0) |
| click | 8.5.1 | BSD-3-Clause |
| defusedxml | 0.7.1 | PSFL; Python Software Foundation License |
| fastapi | 0.168.3 | MIT |
| h11 | 0.16.0 | MIT; MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| Mako | 1.4.3 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| opentelemetry-api | 1.46.2 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.37 | Apache-2.0 |
| PyYAML | 6.0.5 | MIT; MIT License |
| r4pm (optional cross-check) | 0.7.1 | MIT OR Apache-2.0 (LICENSE-MIT and LICENSE-APACHE shipped in the wheel; metadata License field empty) |
| SQLAlchemy | 2.1.10 | MIT |
| starlette | 1.11.2 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.58.0 | BSD-3-Clause |
| uvloop | 0.24.0 | Apache Software License; MIT License |
| watchfiles | 1.3.0 | MIT; MIT License |
| websockets | 17.4 | BSD-3-Clause |

## Frontend production dependencies (5 packages)

| Package | Version | Licence |
|---|---|---|
| js-tokens | 4.0.0 | MIT |
| loose-envify | 1.4.0 | MIT |
| react | 18.3.1 | MIT |
| react-dom | 18.3.1 | MIT |
| scheduler | 0.23.2 | MIT |

## Build and test tools (not shipped to users)
Licence census of top-level packages installed in `frontend/node_modules`: MIT: 86, ISC: 6, Apache-2.0: 3, CC-BY-4.0: 1, BSD-3-Clause: 1. Python dev tools: pytest (MIT), ruff (MIT), playwright (Apache-2.0), pip-licenses (MIT).

Note: `certifi` is MPL-2.0 (file-level copyleft; used unmodified as a dependency of httpx). No GPL, LGPL or AGPL package is in the runtime list.

Machine-readable list: `sbom.cdx.json` (CycloneDX 1.5, runtime components). Method: `pip-licenses` in a clean virtual environment plus `npm ls --omit=dev`. Licence strings are as declared by each package; they were not legally reviewed. This is not legal advice.
