# Scope and architecture

**Scope.** One decision: is a rework loop worth a trial change? Import an event log, find the costly path, compare like with like, simulate one approved policy, export a brief, and later compare the projection with what happened. Out of scope: live system changes, labour costing, scoring of people, object-centric logs, general Petri-net models.

```mermaid
flowchart LR
  subgraph Browser
    UI[React + TypeScript app<br/>theme tokens, process map, charts]
  end
  subgraph Server[FastAPI process]
    API[api.py<br/>auth, roles, tenant scope, contracts]
    SVC[service.py<br/>sources, versions, actions, approvals]
    RUN[runs.py<br/>7 roles, checkpoints, events]
    ENG[engine.py discovery + alignment<br/>sim.py policy + queue<br/>ingest.py parsing + validation]
    LLM[llm.py adapter<br/>offline by default]
    PRE[present.py<br/>presenter redaction, exports, Ask]
  end
  DB[(SQLite or PostgreSQL<br/>Alembic migrations)]
  FS[(data/originals<br/>untouched files)]
  EXT[[Hugging Face / Groq / Ollama<br/>optional]]
  UI -- JSON + SSE --> API --> SVC --> DB
  API --> RUN --> ENG
  RUN --> DB
  SVC --> FS
  RUN -. at most one call per run, assisted/bounded only .-> LLM -.-> EXT
  API --> PRE
```

**Run pipeline (shared run ID, each step checkpointed):** Event Mapping → Process Discovery → Bottleneck Investigation → Conformance Review → Process Optimisation → Simulation → Independent Validation. All seven are deterministic functions. The only model call is an optional ≤80-word explanation in Process Optimisation; its numbers are checked against the evidence and the text is discarded if any number is unsupported.

**Typed boundary.** Every figure is `{kind, value, unit, source}` with kind `observed`, `calculated` or `estimated`. Proposals and model text are `model_suggestion`. Review-history entries are `human_decision`. The validator audits the labels on every run.

**Modes.** Offline: no external request, no proposals from the Ask panel. Assisted: proposals with a diff preview; approval required. Bounded: allow-listed reversible steps (default: save a scenario) apply automatically; everything else still needs approval.
