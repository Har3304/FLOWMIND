"""HTTP API. Every workspace route resolves membership first; a non-member gets 404, never a hint."""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import engine, ingest, llm, present, runs, service
from .config import get_settings
from .db import get_db, new_session, session_scope
from .models import (
    Action,
    Approval,
    Dataset,
    DatasetVersion,
    Idempotency,
    Membership,
    ProjectionRecord,
    ReviewEntry,
    RowIssue,
    Run,
    RunEvent,
    RunStep,
    Scenario,
    SourceFile,
    User,
    Workspace,
)
from .security import ROLE_RANK, hash_token
from .service import Refused


def migrate():
    from alembic.config import Config

    from alembic import command

    root = Path(__file__).resolve().parent.parent
    cfg = Config()
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate()
    runs.mark_interrupted()
    with session_scope() as db:  # expired demo workspaces are removed, with their data
        for ws in db.scalars(select(Workspace).where(Workspace.kind == "demo", Workspace.expires_at < datetime.now(timezone.utc))).all():
            service.wipe_workspace_data(db, ws)
            db.delete(ws)
    yield


app = FastAPI(title="FLOWMIND", version="0.2.0", lifespan=lifespan)


@app.exception_handler(Refused)
async def refused_handler(_: Request, e: Refused):
    return JSONResponse({"detail": str(e)}, status_code=e.status)


# ------------------------------------------------------------ contracts
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ThemePrefs(Strict):
    version: Literal[1] = 1
    preset: Literal["neural-nexus", "porcelain", "blueprint", "copper-atelier", "orchid", "field-notes"] = "field-notes"
    scheme: Literal["light", "dark", "system"] = "system"
    contrast: Literal["normal", "high"] = "normal"
    density: Literal["compact", "comfortable", "spacious"] = "comfortable"
    motion: Literal["full", "reduced", "off"] = "full"
    typeScale: float = Field(1.0, ge=0.85, le=1.3)
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")


class Mapping(Strict):
    case: str
    activity: str
    timestamp: str
    lifecycle: str | None = None
    timezone_column: str | None = None
    default_timezone: str = "UTC"
    resource: str | None = None
    event_id: str | None = None
    sequence: str | None = None
    lifecycle_map: dict[str, Literal["start", "complete"]] = {"complete": "complete", "start": "start"}
    end_activities: list[str] = []
    attributes: list[str] = []


class Policy(Strict):
    kind: Literal["reduce_rework_wait", "cap_rework_wait", "skip_activity"]
    fraction: float | None = Field(None, ge=0, le=1)
    cap_hours: float | None = Field(None, ge=0, le=100000)
    activity: str | None = None


class RunIn(Strict):
    dataset_id: str
    followup_dataset_id: str | None = None
    policy: Policy | None = None
    focus_activity: str | None = None
    seed: int = Field(1, ge=0, le=2**31)
    replications: int = Field(500, ge=50, le=5000)
    step_mode: bool = False
    name: str = ""


class DatasetIn(Strict):
    source_id: str
    mapping: Mapping
    name: str = ""
    period: Literal["baseline", "followup"] = "baseline"


class SqlIn(Strict):
    url: str
    table: str


class ActionIn(Strict):
    kind: str
    payload: dict
    note: str = ""


class AskIn(Strict):
    run_id: str
    record: dict = {}
    intent: str


class ModelSpec(Strict):
    steps: list[dict]
    end_activities: list[str] = []


class WsPatch(Strict):
    mode: Literal["offline", "assisted", "bounded"] | None = None
    default_theme: ThemePrefs | None = None
    name: str | None = None


# ------------------------------------------------------------ auth
def current_user(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "sign in required")
    u = db.scalar(select(User).where(User.token_hash == hash_token(authorization[7:].strip())))
    if not u:
        raise HTTPException(401, "sign in required")
    return u


class Ctx:
    def __init__(self, db, user, ws, role, presenter):
        self.db, self.user, self.ws, self.role, self.presenter = db, user, ws, role, presenter


def ctx(min_role: str):
    def dep(ws_id: str, user: User = Depends(current_user), db: Session = Depends(get_db), x_flowmind_view: str | None = Header(None)) -> Ctx:
        m = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == ws_id))
        ws = db.get(Workspace, ws_id) if m else None
        if not m or not ws:
            raise HTTPException(404, "not found")
        if ROLE_RANK[m.role] < ROLE_RANK[min_role]:
            raise HTTPException(403, f"your role ({m.role}) cannot do this")
        return Ctx(db, user, ws, m.role, m.role == "presenter" or x_flowmind_view == "presenter")

    return dep


viewer, analyst, reviewer, admin = ctx("viewer"), ctx("analyst"), ctx("reviewer"), ctx("admin")


def ws_json(ws: Workspace, role: str) -> dict:
    return {"id": ws.id, "name": ws.name, "kind": ws.kind, "mode": ws.mode, "role": role, "policy": ws.policy, "default_theme": ws.default_theme,
            "expires_at": ws.expires_at.isoformat() if ws.expires_at else None}


def idem(db: Session, c: Ctx, key: str | None, endpoint: str):
    if not key:
        return None
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,80}", key):
        raise HTTPException(422, "Idempotency-Key must be 8-80 URL-safe characters")
    row = db.get(Idempotency, (key, c.user.id, c.ws.id, endpoint))
    return row.response if row else None


def idem_store(db: Session, c: Ctx, key: str | None, endpoint: str, response: dict):
    if key:
        db.add(Idempotency(key=key, user_id=c.user.id, workspace_id=c.ws.id, endpoint=endpoint, response=response))


# ------------------------------------------------------------ public + identity
@app.get("/api/health")
def health():
    return {"ok": True, "version": app.version}


@app.post("/api/demo/session")
def demo_session(db: Session = Depends(get_db)):
    """Public demo entry: a private, expiring workspace with synthetic data, loaded through the normal import path."""
    if (db.scalar(select(func.count()).select_from(Workspace).where(Workspace.kind == "demo")) or 0) >= get_settings().demo_session_limit:
        raise HTTPException(429, "demo capacity reached; try again later")
    user, tok = service.create_user(db, "Demo visitor", is_demo=True)
    ws = service.create_workspace(db, "Demo: order approvals", "demo", user)
    ds = service.seed_demo(db, ws, user)
    v = db.get(DatasetVersion, ds.active_version_id)
    r = runs.create_run(db, ws, user, v, {"policy": {"kind": "reduce_rework_wait", "fraction": 0.5}, "seed": 1, "replications": 500}, name="Halve the approval loop wait")
    db.commit()
    runs.execute(r.id)
    return {"token": tok, "workspace_id": ws.id, "run_id": r.id, "dataset_id": ds.id}


@app.get("/api/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    ms = db.execute(select(Membership, Workspace).join(Workspace, Workspace.id == Membership.workspace_id).where(Membership.user_id == user.id)).all()
    return {"user": {"id": user.id, "name": user.name, "is_demo": user.is_demo}, "prefs": user.prefs,
            "workspaces": [ws_json(w, m.role) for m, w in ms], "llm": llm.get_client().status()}


@app.put("/api/me/prefs")
def put_prefs(p: ThemePrefs, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.prefs = p.model_dump()
    db.commit()
    return user.prefs


@app.delete("/api/me/prefs")
def del_prefs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.prefs = None
    db.commit()
    return {"ok": True}


class NameIn(Strict):
    name: str = Field(min_length=1, max_length=120)


@app.post("/api/workspaces")
def new_workspace(b: NameIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A fresh workspace is always empty. Sample records are never placed in it."""
    ws = service.create_workspace(db, b.name, "standard", user)
    db.commit()
    return ws_json(ws, "admin")


@app.get("/api/ws/{ws_id}")
def get_ws(c: Ctx = Depends(viewer)):
    return {**ws_json(c.ws, c.role), "llm": llm.get_client().status(), "roles": runs.ROLES,
            "functions": {"ask_panel_model_text": c.ws.mode != "offline" and llm.get_client().status()["available"], "ask_panel_proposals": c.ws.mode != "offline",
                          "auto_apply": c.ws.mode == "bounded", "postgres_sources": _has_psycopg()}}


def _has_psycopg() -> bool:
    try:
        import psycopg  # noqa: F401
        return True
    except ImportError:
        return False


@app.patch("/api/ws/{ws_id}")
def patch_ws(b: WsPatch, c: Ctx = Depends(admin)):
    rechecked = 0
    if b.name:
        c.ws.name = b.name[:120]
    if b.default_theme is not None:
        c.ws.default_theme = b.default_theme.model_dump()
    if b.mode and b.mode != c.ws.mode:
        old = c.ws.mode
        c.ws.mode = b.mode
        c.db.flush()
        rechecked = service.recheck_actions(c.db, c.ws, f"mode changed {old} to {b.mode}")
        service.log_review(c.db, c.ws.id, "mode_changed", b.mode, c.user, f"{old} to {b.mode}; {rechecked} pending action(s) invalidated")
    c.db.commit()
    return {**ws_json(c.ws, c.role), "pending_actions_invalidated": rechecked}


class MemberIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    role: Literal["viewer", "presenter", "analyst", "reviewer", "admin"]


@app.post("/api/ws/{ws_id}/members")
def add_member(b: MemberIn, c: Ctx = Depends(admin)):
    u, tok = service.create_user(c.db, b.name, is_demo=c.ws.kind == "demo")
    c.db.add(Membership(user_id=u.id, workspace_id=c.ws.id, role=b.role))
    c.db.commit()
    return {"user_id": u.id, "name": u.name, "role": b.role, "token": tok, "note": "This token is shown once."}


@app.post("/api/ws/{ws_id}/demo/reset")
def demo_reset(c: Ctx = Depends(admin)):
    if c.ws.kind != "demo":
        raise HTTPException(403, "only a demo workspace can be reset")
    service.wipe_workspace_data(c.db, c.ws)
    c.ws.mode = "offline"
    ds = service.seed_demo(c.db, c.ws, c.user)
    r = runs.create_run(c.db, c.ws, c.user, c.db.get(DatasetVersion, ds.active_version_id), {"policy": {"kind": "reduce_rework_wait", "fraction": 0.5}, "seed": 1, "replications": 500}, name="Halve the approval loop wait")
    c.db.commit()
    runs.execute(r.id)
    return {"run_id": r.id, "dataset_id": ds.id}


class FollowIn(Strict):
    extra_hours: float = Field(30.0, ge=0, le=500)


@app.post("/api/ws/{ws_id}/demo/followup")
def demo_followup(b: FollowIn, c: Ctx = Depends(analyst)):
    ds = service.seed_followup(c.db, c.ws, c.user, b.extra_hours)
    c.db.commit()
    return {"dataset_id": ds.id}


# ------------------------------------------------------------ sources and datasets
def source_json(s: SourceFile, presenter: bool) -> dict:
    return {"id": s.id, "filename": "hidden in presenter view" if presenter else s.filename, "kind": s.kind, "sha256": s.sha256[:16], "size_bytes": s.size_bytes,
            "columns": s.columns, "row_count": s.row_count, "origin": {} if presenter else s.origin, "created_at": s.created_at.isoformat(),
            "suggested_mapping": {"kind": "model_suggestion", "value": ingest.suggest_mapping(s.columns), "source": "column-name rules"}}


@app.post("/api/ws/{ws_id}/sources")
async def upload_source(file: UploadFile = File(...), c: Ctx = Depends(analyst)):
    mx = get_settings().max_upload_bytes
    data = await file.read(mx + 1)
    if len(data) > mx:
        raise HTTPException(413, f"file is larger than {mx} bytes")
    name = file.filename or "upload"
    kind = "xes" if name.lower().endswith(".xes") else "csv" if name.lower().endswith((".csv", ".txt", ".tsv")) else None
    if not kind:
        raise HTTPException(415, "upload a .csv or .xes file")
    s = service.store_source(c.db, c.ws, c.user, name, kind, data)
    c.db.commit()
    return source_json(s, False)


@app.post("/api/ws/{ws_id}/sources/sql")
def connect_sql(b: SqlIn, c: Ctx = Depends(analyst)):
    st = get_settings()
    if st.sql_allow_dir is None and b.url.startswith("sqlite"):
        raise HTTPException(409, "SQLite sources are disabled until FLOWMIND_SQL_ALLOW_DIR is set on the server")
    try:
        cols, rows, origin = ingest.read_sql(b.url, b.table, st.max_rows, st.sql_allow_dir)
    except ingest.SourceError as e:
        raise HTTPException(422, str(e)) from e
    data = "\n".join(json.dumps(r, sort_keys=False) for r in rows).encode()
    s = service.store_source(c.db, c.ws, c.user, f"{origin['table']}.snapshot", "sql", data, origin)
    c.db.commit()
    return source_json(s, False)


@app.get("/api/ws/{ws_id}/sources")
def list_sources(c: Ctx = Depends(viewer)):
    return [source_json(s, c.presenter) for s in c.db.scalars(select(SourceFile).where(SourceFile.workspace_id == c.ws.id).order_by(SourceFile.created_at.desc())).all()]


@app.post("/api/ws/{ws_id}/sources/{source_id}/preview")
def preview_source(source_id: str, m: Mapping, c: Ctx = Depends(analyst)):
    return service.preview(c.db, c.ws, service.get_source(c.db, c.ws.id, source_id), m.model_dump())


def dataset_json(db: Session, d: Dataset) -> dict:
    vs = db.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == d.id).order_by(DatasetVersion.version_no)).all()
    return {"id": d.id, "name": d.name, "period": d.period, "source_id": d.source_file_id, "active_version_id": d.active_version_id,
            "versions": [{"id": v.id, "version_no": v.version_no, "content_hash": v.content_hash[:16], "stats": v.stats, "corrections": v.corrections, "mapping": v.mapping,
                          "created_at": v.created_at.isoformat(), "valid_from": v.valid_from.isoformat() if v.valid_from else None,
                          "valid_to": v.valid_to.isoformat() if v.valid_to else None, "active": v.id == d.active_version_id} for v in vs]}


@app.post("/api/ws/{ws_id}/datasets")
def create_dataset(b: DatasetIn, c: Ctx = Depends(analyst), idempotency_key: str | None = Header(None)):
    hit = idem(c.db, c, idempotency_key, "datasets")
    if hit:
        return hit
    ds, _ = service.create_dataset(c.db, c.ws, c.user, service.get_source(c.db, c.ws.id, b.source_id), b.mapping.model_dump(), b.name, b.period)
    out = dataset_json(c.db, ds)
    idem_store(c.db, c, idempotency_key, "datasets", out)
    service.log_review(c.db, c.ws.id, "dataset_imported", ds.id, c.user, f"{ds.name}: mapping confirmed")
    c.db.commit()
    return out


@app.get("/api/ws/{ws_id}/datasets")
def list_datasets(c: Ctx = Depends(viewer)):
    return [dataset_json(c.db, d) for d in c.db.scalars(select(Dataset).where(Dataset.workspace_id == c.ws.id).order_by(Dataset.created_at)).all()]


@app.get("/api/ws/{ws_id}/datasets/{ds_id}/issues")
def dataset_issues(ds_id: str, c: Ctx = Depends(viewer)):
    ds = service.get_dataset(c.db, c.ws.id, ds_id)
    if c.presenter:
        raise HTTPException(403, "row-level issues are hidden in presenter view")
    rows = c.db.scalars(select(RowIssue).where(RowIssue.version_id == ds.active_version_id, RowIssue.workspace_id == c.ws.id).order_by(RowIssue.row_no).limit(500)).all()
    return [{"row_no": r.row_no, "disposition": r.disposition, "reason": r.reason, "detail": r.detail, "case": r.case_alias, "event_id": r.event_id} for r in rows]


class RevertIn(Strict):
    version_id: str


@app.post("/api/ws/{ws_id}/datasets/{ds_id}/revert")
def revert_dataset(ds_id: str, b: RevertIn, c: Ctx = Depends(reviewer)):
    ds = service.get_dataset(c.db, c.ws.id, ds_id)
    v = service.revert(c.db, c.ws, ds, b.version_id)
    service.log_review(c.db, c.ws.id, "dataset_reverted", ds.id, c.user, f"active version set to v{v.version_no}")
    c.db.commit()
    return dataset_json(c.db, ds)


@app.get("/api/ws/{ws_id}/model")
def get_model(c: Ctx = Depends(viewer)):
    m = service.active_model(c.db, c.ws.id)
    return {"model": None} if not m else {"model": {"id": m.id, "version_no": m.version_no, "spec": m.spec, "reviewed_at": m.reviewed_at.isoformat()}}


# ------------------------------------------------------------ runs
def get_run(db: Session, ws_id: str, run_id: str) -> Run:
    r = db.scalar(select(Run).where(Run.id == run_id, Run.workspace_id == ws_id))
    if not r:
        raise HTTPException(404, "not found")
    return r


def run_json(db: Session, r: Run, full: bool, presenter: bool) -> dict:
    v = db.get(DatasetVersion, r.version_id)
    ds = db.get(Dataset, v.dataset_id) if v else None
    stale = bool(ds and ds.active_version_id != r.version_id)
    steps = db.scalars(select(RunStep).where(RunStep.run_id == r.id).order_by(RunStep.idx)).all()
    out = {"id": r.id, "name": r.name, "status": r.status, "params": r.params, "input_hash": r.input_hash[:16], "step_mode": r.step_mode, "error": r.error,
           "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat(), "dataset_id": ds.id if ds else None, "dataset_name": ds.name if ds else None,
           "version_no": v.version_no if v else None, "stale": stale, "has_followup": bool(r.followup_version_id),
           "steps": [{"name": n, "title": runs.ROLES[i]["title"], "status": next((s.status for s in steps if s.name == n), "pending"),
                      "duration_ms": next((s.duration_ms for s in steps if s.name == n), None)} for i, n in enumerate(runs.STEP_NAMES)]}
    if full:
        res = r.result
        if res is None and steps:  # partial result while paused, running or failed
            res = {"partial": True, "run_id": r.id, "input_hash": r.input_hash, "steps_done": {s.name: s.output for s in steps}, "trace": [s.trace for s in steps]}
        out["result"] = present.presenter(res) if (res and presenter) else res
    return out


@app.post("/api/ws/{ws_id}/runs")
def create_run(b: RunIn, c: Ctx = Depends(analyst), idempotency_key: str | None = Header(None)):
    hit = idem(c.db, c, idempotency_key, "runs")
    if hit:
        return hit
    ds = service.get_dataset(c.db, c.ws.id, b.dataset_id)
    fu = service.get_dataset(c.db, c.ws.id, b.followup_dataset_id) if b.followup_dataset_id else None
    params = {"policy": b.policy.model_dump(exclude_none=True) if b.policy else None, "focus_activity": b.focus_activity, "seed": b.seed, "replications": b.replications}
    r = runs.create_run(c.db, c.ws, c.user, c.db.get(DatasetVersion, ds.active_version_id), params,
                        c.db.get(DatasetVersion, fu.active_version_id) if fu else None, b.step_mode, b.name)
    out = {"run_id": r.id, "status": r.status}
    idem_store(c.db, c, idempotency_key, "runs", out)
    c.db.commit()
    if not b.step_mode:
        if get_settings().sync_runs:
            runs.execute(r.id)
        else:
            runs.start_background(r.id)
    return out


@app.get("/api/ws/{ws_id}/runs")
def list_runs(c: Ctx = Depends(viewer)):
    return [run_json(c.db, r, False, c.presenter) for r in c.db.scalars(select(Run).where(Run.workspace_id == c.ws.id).order_by(Run.created_at.desc()).limit(100)).all()]


@app.get("/api/ws/{ws_id}/runs/{run_id}")
def read_run(run_id: str, c: Ctx = Depends(viewer)):
    return run_json(c.db, get_run(c.db, c.ws.id, run_id), True, c.presenter)


@app.post("/api/ws/{ws_id}/runs/{run_id}/step")
def step_run(run_id: str, c: Ctx = Depends(analyst)):
    r = get_run(c.db, c.ws.id, run_id)
    if r.status != "paused":
        raise HTTPException(409, f"run is {r.status}")
    c.db.commit()
    runs.execute(run_id, only_one=True)
    c.db.expire_all()
    return run_json(c.db, get_run(c.db, c.ws.id, run_id), False, c.presenter)


@app.post("/api/ws/{ws_id}/runs/{run_id}/cancel")
def cancel_run(run_id: str, c: Ctx = Depends(analyst)):
    r = get_run(c.db, c.ws.id, run_id)
    if r.status in ("succeeded", "failed", "cancelled"):
        raise HTTPException(409, f"run is {r.status}")
    runs.request_cancel(c.db, r)
    c.db.commit()
    return {"status": r.status, "cancel_requested": True}


@app.post("/api/ws/{ws_id}/runs/{run_id}/resume")
def resume_run(run_id: str, c: Ctx = Depends(analyst)):
    """Replay from checkpoints: completed steps are kept, the rest run."""
    r = get_run(c.db, c.ws.id, run_id)
    if r.status not in ("interrupted", "paused", "failed"):
        raise HTTPException(409, f"run is {r.status}")
    r.status, r.error, r.step_mode = "queued", None, False
    runs.emit(c.db, r.id, "run_resumed", {})
    c.db.commit()
    if get_settings().sync_runs:
        runs.execute(run_id)
    else:
        runs.start_background(run_id)
    return {"status": "queued"}


@app.get("/api/ws/{ws_id}/runs/{run_id}/events.json")
def run_events_json(run_id: str, after: int = 0, c: Ctx = Depends(viewer)):
    get_run(c.db, c.ws.id, run_id)
    evs = c.db.scalars(select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.seq > after).order_by(RunEvent.seq)).all()
    return [{"seq": e.seq, "type": e.type, "payload": e.payload, "ts": e.ts.isoformat()} for e in evs]


@app.get("/api/ws/{ws_id}/runs/{run_id}/events")
async def run_events_sse(run_id: str, after: int = 0, last_event_id: str | None = Header(None), c: Ctx = Depends(viewer)):
    """Server-sent events. Reconnect with Last-Event-ID (or ?after=) and nothing is repeated or lost."""
    get_run(c.db, c.ws.id, run_id)
    start = max(after, int(last_event_id) if last_event_id and last_event_id.isdigit() else 0)
    c.db.close()

    async def gen():
        seq = start
        idle = 0
        while idle < 600:
            db = new_session()
            try:
                evs = db.scalars(select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.seq > seq).order_by(RunEvent.seq)).all()
                status = db.scalar(select(Run.status).where(Run.id == run_id))
            finally:
                db.close()
            for e in evs:
                seq = e.seq
                yield f"id: {e.seq}\nevent: {e.type}\ndata: {json.dumps({'seq': e.seq, 'type': e.type, 'payload': e.payload, 'ts': e.ts.isoformat()})}\n\n"
            if not evs:
                if status in ("succeeded", "failed", "cancelled", "paused", "interrupted"):
                    yield "event: idle\ndata: {}\n\n"
                    return
                idle += 1
                await asyncio.sleep(0.15)
            else:
                idle = 0

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/api/ws/{ws_id}/runs/{run_id}/cases/{alias}")
def case_trace(run_id: str, alias: str, c: Ctx = Depends(viewer)):
    r = get_run(c.db, c.ws.id, run_id)
    if c.presenter:  # presenter view only knows ordinal labels; real aliases are not accepted
        steps = {s.name: s.output for s in c.db.scalars(select(RunStep).where(RunStep.run_id == r.id)).all()}
        back = {v: k for k, v in present.alias_map(r.result or {"steps_done": steps}).items()}
        if alias not in back:
            raise HTTPException(404, "not found")
        alias = back[alias]
    tr = engine.case_trace(service.events_for(c.db, c.ws.id, r.version_id), alias)
    if not tr:
        raise HTTPException(404, "not found")
    if c.presenter:
        t0 = datetime.fromisoformat(tr[0]["ts"])
        tr = [{"seq": t["seq"], "activity": t["activity"], "lifecycle": t["lifecycle"], "offset_h": (datetime.fromisoformat(t["ts"]) - t0).total_seconds() / 3600, "wait_h": t["wait_h"]} for t in tr]
    return {"case": "hidden in presenter view" if c.presenter else alias, "anonymized": True, "events": tr,
            "note": "Case and resource identifiers are workspace-scoped aliases; the raw identifiers stay in the stored original."}


@app.get("/api/ws/{ws_id}/runs/{run_id}/export")
def export_run(run_id: str, format: Literal["json", "csv", "html"] = "html", c: Ctx = Depends(viewer)):
    r = get_run(c.db, c.ws.id, run_id)
    if not r.result:
        raise HTTPException(409, "the run has no result yet")
    res = present.presenter(r.result) if c.presenter else r.result
    if format == "html":
        body = present.brief_html(res, r.name, c.ws.name, r.created_at.strftime("%Y-%m-%d %H:%M UTC"))
        return Response(body, media_type="text/html", headers={"Content-Disposition": f'attachment; filename="flowmind-brief-{r.id[:8]}.html"', "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})
    if ROLE_RANK[c.role] < ROLE_RANK["analyst"] or c.presenter:
        raise HTTPException(403, "data exports need the analyst role; the decision brief is available to you")
    if format == "csv":
        return PlainTextResponse(present.edges_csv(res), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="flowmind-edges-{r.id[:8]}.csv"'})
    return JSONResponse(res, headers={"Content-Disposition": f'attachment; filename="flowmind-run-{r.id[:8]}.json"'})


# ------------------------------------------------------------ actions, approvals, review
def action_json(db: Session, a: Action) -> dict:
    ap = db.scalar(select(Approval).where(Approval.action_id == a.id).order_by(Approval.created_at.desc()))
    return {"id": a.id, "kind": a.kind, "payload": a.payload, "diff": a.diff, "status": a.status, "origin": a.origin, "note": a.note, "input_hash": a.input_hash[:16],
            "proposed_by": a.proposed_by, "created_at": a.created_at.isoformat(), "reversible": a.kind in service.REVERSIBLE,
            "approval": None if not ap else {"reviewer_id": ap.reviewer_id, "input_hash": ap.input_hash[:16], "expires_at": ap.expires_at.isoformat(), "valid": ap.valid, "invalid_reason": ap.invalid_reason}}


@app.post("/api/ws/{ws_id}/actions")
def propose_action(b: ActionIn, c: Ctx = Depends(analyst)):
    a = service.propose(c.db, c.ws, c.user, b.kind, b.payload, "human", b.note)
    c.db.commit()
    return action_json(c.db, a)


@app.get("/api/ws/{ws_id}/actions")
def list_actions(c: Ctx = Depends(viewer)):
    return [action_json(c.db, a) for a in c.db.scalars(select(Action).where(Action.workspace_id == c.ws.id).order_by(Action.created_at.desc()).limit(200)).all()]


@app.post("/api/ws/{ws_id}/actions/{action_id}/{verb}")
def act(action_id: str, verb: Literal["approve", "apply", "reject", "undo"], c: Ctx = Depends(analyst)):
    a = service.get_action(c.db, c.ws.id, action_id)
    if verb in ("approve", "reject", "undo") and ROLE_RANK[c.role] < ROLE_RANK["reviewer"]:
        raise HTTPException(403, f"your role ({c.role}) cannot do this")
    try:
        if verb == "approve":
            service.approve(c.db, c.ws, a, c.user)
        elif verb == "apply":
            service.apply_action(c.db, c.ws, a, c.user)
        elif verb == "undo":
            service.undo_action(c.db, c.ws, a, c.user)
        else:
            if a.status not in ("proposed", "approved"):
                raise Refused(f"action is {a.status}", 409)
            a.status = "rejected"
            service.log_review(c.db, c.ws.id, "rejected", a.id, c.user, a.kind)
    except Refused:
        c.db.commit()  # keep the invalidation or expiry that caused the refusal
        raise
    c.db.commit()
    return action_json(c.db, a)


@app.get("/api/ws/{ws_id}/reviews")
def reviews(c: Ctx = Depends(viewer)):
    rows = c.db.scalars(select(ReviewEntry).where(ReviewEntry.workspace_id == c.ws.id).order_by(ReviewEntry.pk.desc()).limit(300)).all()
    return [{"kind": r.kind, "ref": r.ref, "actor": "Reviewer" if c.presenter else r.actor_name, "note": r.note, "at": r.created_at.isoformat(), "type": "human_decision"} for r in rows]


@app.get("/api/ws/{ws_id}/scenarios")
def scenarios(c: Ctx = Depends(viewer)):
    rows = c.db.scalars(select(Scenario).where(Scenario.workspace_id == c.ws.id).order_by(Scenario.created_at.desc())).all()
    return [{"id": s.id, "name": s.name, "version_no": s.version_no, "policy": s.policy, "created_at": s.created_at.isoformat()} for s in rows]


@app.get("/api/ws/{ws_id}/projections")
def projections(c: Ctx = Depends(viewer)):
    rows = c.db.scalars(select(ProjectionRecord).where(ProjectionRecord.workspace_id == c.ws.id).order_by(ProjectionRecord.created_at.desc())).all()
    return [{"id": p.id, "run_id": p.run_id, "policy": p.policy, "comparison": p.comparison, "confounders": p.confounders, "created_at": p.created_at.isoformat()} for p in rows]


@app.get("/api/ws/{ws_id}/ask/suggestions")
def ask_suggestions(type: str = "run", c: Ctx = Depends(viewer)):
    return [{"intent": i, "label": label} for i, label in present.SUGGESTIONS.get(type, present.SUGGESTIONS["run"])]


@app.post("/api/ws/{ws_id}/ask")
def ask(b: AskIn, c: Ctx = Depends(viewer)):
    r = get_run(c.db, c.ws.id, b.run_id)
    if not r.result:
        raise HTTPException(409, "the run has no result yet")
    ans = present.answer(r.result, b.record, b.intent)
    ans["mode"] = c.ws.mode
    if ans["proposal"]:
        if c.ws.mode == "offline":
            ans["proposal"] = None
            ans["unavailable"] = "Proposing changes from the Ask panel is off in offline mode. An admin can switch the workspace to assisted mode."
        elif ROLE_RANK[c.role] < ROLE_RANK["analyst"] or c.presenter:
            ans["proposal"] = None
            ans["unavailable"] = "Your role can read answers but not propose changes."
        else:  # preview only: the caller must POST the proposal to /ask/propose to create it
            ans["proposal"]["preview"] = service._diff(c.db, c.ws, ans["proposal"]["kind"], ans["proposal"]["payload"])
    return ans


@app.post("/api/ws/{ws_id}/ask/propose")
def ask_propose(b: ActionIn, c: Ctx = Depends(analyst)):
    a = service.propose(c.db, c.ws, c.user, b.kind, b.payload, "ask_panel", b.note)
    c.db.commit()
    return action_json(c.db, a)


# ------------------------------------------------------------ static frontend
def _dist() -> Path:
    return Path(get_settings().frontend_dist).resolve()


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    d = _dist()
    if path.startswith("api/"):
        raise HTTPException(404, "not found")
    f = (d / path).resolve()
    if path and f.is_file() and d in f.parents:
        return FileResponse(f)
    idx = d / "index.html"
    if idx.is_file():
        return FileResponse(idx, headers={"Cache-Control": "no-cache"})
    return PlainTextResponse("FLOWMIND API is running. The web app has not been built: run `npm run build` in frontend/.", status_code=200)
