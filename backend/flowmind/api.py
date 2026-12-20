"""HTTP API. Every workspace route resolves membership first; a non-member gets 404, never a hint."""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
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
    AuditLog,
    Dataset,
    DatasetVersion,
    Idempotency,
    Investigation,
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
from .security import LIMITS, ROLE_RANK, hash_token, new_token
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
        for ws in db.scalars(select(Workspace).where(Workspace.expires_at.is_not(None), Workspace.expires_at < datetime.now(timezone.utc))).all():
            service.wipe_workspace_data(db, ws)
            db.delete(ws)
    yield


app = FastAPI(title="FLOWMIND", version="0.3.0", lifespan=lifespan)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def audit_and_limit(request: Request, call_next):
    """Per-token request ceiling, then an audit row for every change, export and refused request."""
    path, method = request.url.path, request.method
    auth_h = request.headers.get("authorization", "")
    th = hash_token(auth_h[7:].strip()) if auth_h.lower().startswith("bearer ") else None
    if path.startswith("/api/") and th and not LIMITS.hit("req:" + th, get_settings().request_rate_limit):
        return JSONResponse({"detail": "too many requests; slow down"}, status_code=429, headers={"Retry-After": "60"})
    response = await call_next(request)
    if path.startswith("/api/") and (method != "GET" or "/export" in path or response.status_code in (401, 403, 404, 429)) and not path.endswith("/events"):
        m = re.match(r"^/api/ws/([0-9a-f]{32})(/.*)?$", path)
        route = re.sub(r"[0-9a-f]{32}", ":id", path)[:200]
        try:
            with session_scope() as db:
                uid = db.scalar(select(User.id).where(User.token_hash == th)) if th else None
                ws_id = m.group(1) if m and db.get(Workspace, m.group(1)) else None
                db.add(AuditLog(workspace_id=ws_id, user_id=uid, method=method, route=route, status=response.status_code, client=client_key(request)[:64]))
        except Exception:  # auditing must never break the request it records
            pass
    return response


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





class WsPatch(Strict):
    mode: Literal["offline", "assisted", "bounded"] | None = None
    default_theme: ThemePrefs | None = None
    name: str | None = None


# ------------------------------------------------------------ auth
def current_user(request: Request, authorization: str | None = Header(None), db: Session = Depends(get_db)) -> User:
    st = get_settings()
    key = "authfail:" + client_key(request)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "sign in required")
    u = db.scalar(select(User).where(User.token_hash == hash_token(authorization[7:].strip())))
    exp = u.token_expires_at if u else None
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if not u or u.revoked or (exp is not None and exp < datetime.now(timezone.utc)):
        # Only failed attempts are throttled: a valid token is never locked out by someone else's guesses.
        if not LIMITS.hit(key, st.auth_fail_limit):
            raise HTTPException(429, "too many failed sign-in attempts; wait a minute", headers={"Retry-After": "60"})
        raise HTTPException(401, "sign in required" if not u else "this access token has expired or was revoked")
    return u


@app.post("/api/auth/rotate")
def rotate_token(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Issue a new token and invalidate the old one immediately."""
    tok = new_token()
    st = get_settings()
    user.token_hash = hash_token(tok)
    user.token_expires_at = datetime.now(timezone.utc) + timedelta(hours=st.demo_ttl_hours if user.is_demo else st.token_ttl_hours)
    db.commit()
    return {"token": tok, "expires_at": user.token_expires_at.isoformat()}


@app.post("/api/auth/revoke")
def revoke_self(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.revoked = True
    db.commit()
    return {"revoked": True}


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
def demo_session(request: Request, db: Session = Depends(get_db)):
    """Public demo entry: a private, expiring workspace with synthetic data, loaded through the normal import path."""
    if not LIMITS.hit("demo:" + client_key(request), get_settings().demo_rate_limit):
        raise HTTPException(429, "too many demo sessions from this address; wait a minute", headers={"Retry-After": "60"})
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
    return {"user": {"id": user.id, "name": user.name, "is_demo": user.is_demo, "token_expires_at": user.token_expires_at.isoformat() if user.token_expires_at else None}, "prefs": user.prefs,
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
    owned = db.scalar(select(func.count()).select_from(Membership).where(Membership.user_id == user.id)) or 0
    if user.is_demo and owned >= 2:
        raise HTTPException(429, "a demo visitor can create one extra workspace; sign in with a full account for more")
    ws = service.create_workspace(db, b.name, "standard", user)
    if user.is_demo:  # a demo visitor's workspace expires with the demo and keeps the demo ceilings
        ws.expires_at = user.token_expires_at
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


@app.get("/api/ws/{ws_id}/members")
def list_members(c: Ctx = Depends(admin)):
    rows = c.db.execute(select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.workspace_id == c.ws.id)).all()
    return [{"user_id": u.id, "name": u.name, "role": m.role, "revoked": u.revoked, "token_expires_at": u.token_expires_at.isoformat() if u.token_expires_at else None} for m, u in rows]


@app.delete("/api/ws/{ws_id}/members/{user_id}")
def remove_member(user_id: str, c: Ctx = Depends(admin)):
    """Remove access. The member's token stops working at once if this was their only workspace."""
    m = c.db.get(Membership, (user_id, c.ws.id))
    if not m or user_id == c.user.id:
        raise HTTPException(404 if not m else 409, "not found" if not m else "you cannot remove yourself")
    c.db.delete(m)
    c.db.flush()
    if not c.db.scalar(select(func.count()).select_from(Membership).where(Membership.user_id == user_id)):
        c.db.get(User, user_id).revoked = True
    service.log_review(c.db, c.ws.id, "member_removed", user_id, c.user, "access removed")
    c.db.commit()
    return {"removed": True}


@app.get("/api/ws/{ws_id}/audit")
def audit_log(c: Ctx = Depends(admin)):
    rows = c.db.scalars(select(AuditLog).where(AuditLog.workspace_id == c.ws.id).order_by(AuditLog.pk.desc()).limit(300)).all()
    return [{"at": r.at.isoformat(), "user_id": r.user_id, "method": r.method, "route": r.route, "status": r.status} for r in rows]


def demo_guard(c: Ctx, what: str):
    """Public demo workspaces have hard resource ceilings."""
    if c.ws.kind != "demo" and not c.user.is_demo:
        return
    st = get_settings()
    if what == "dataset" and (c.db.scalar(select(func.count()).select_from(Dataset).where(Dataset.workspace_id == c.ws.id)) or 0) >= st.demo_max_datasets:
        raise HTTPException(429, f"demo workspaces are limited to {st.demo_max_datasets} datasets; reset the demo to continue")
    n_runs = (c.db.scalar(select(func.count()).select_from(Run).where(Run.workspace_id == c.ws.id)) or 0) + (c.db.scalar(select(func.count()).select_from(Investigation).where(Investigation.workspace_id == c.ws.id)) or 0)
    if what == "run" and n_runs >= st.demo_max_runs:
        raise HTTPException(429, f"demo workspaces are limited to {st.demo_max_runs} runs and investigations; reset the demo to continue")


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
    demo_guard(c, "dataset")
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
    mx = get_settings().demo_max_upload_bytes if (c.ws.kind == "demo" or c.user.is_demo) else get_settings().max_upload_bytes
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
    demo_guard(c, "dataset")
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
    from . import ptree
    from .models import ReviewedModel
    ms = c.db.scalars(select(ReviewedModel).where(ReviewedModel.workspace_id == c.ws.id).order_by(ReviewedModel.version_no.desc())).all()
    hist = [{"id": m.id, "version_no": m.version_no, "active": m.active, "reviewed_at": m.reviewed_at.isoformat(), "kind": "sequence" if ptree.is_sequence_spec(m.spec) else "tree",
             "notation": ptree.notation(ptree.spec_tree(m.spec)), "spec": m.spec} for m in ms]
    return {"model": next((h for h in hist if h["active"]), None), "history": hist}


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
    sm = (r.result or {}).get("simulation") or {}
    out["summary"] = None if not r.result or sm.get("skipped") else {"policy": sm["policy"], "modeled_reduction_case_hours": sm["modeled_reduction_case_hours"], "interval": sm["reduction_interval_95"],
                                                                      "observed_extra_case_hours": sm["observed_extra_case_hours"]}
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
    demo_guard(c, "run")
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


# ------------------------------------------------------------ adaptive investigations
class InvestigationIn(Strict):
    dataset_id: str
    objective: str = Field(min_length=4, max_length=600)
    planner: Literal["auto", "rules", "model"] = "auto"
    seed: int = Field(1, ge=0, le=2**31)


def inv_json(i: Investigation, presenter: bool) -> dict:
    st = i.state or {}
    return {"id": i.id, "objective": i.objective, "planner": i.planner, "status": i.status, "created_at": i.created_at.isoformat(), "updated_at": i.updated_at.isoformat(),
            "state": present.presenter(st) if presenter and st else st}


def run_investigation(inv_id: str):
    from . import agent

    with session_scope() as db:
        i = db.get(Investigation, inv_id)
        ws = db.get(Workspace, i.workspace_id)
        v = db.get(DatasetVersion, i.version_id)
        evs = service.events_for(db, ws.id, v.id)
        m = service.active_model(db, ws.id)
        inv = agent.Investigation(evs, (v.mapping or {}).get("end_activities") or [], m.spec if m else None, list((ws.policy or {}).get("approved_policies", [])), i.objective,
                                  seed=int((i.state or {}).get("seed", 1)), stats=v.stats)
        planner = agent.ModelPlanner(llm.get_client(), get_settings().agent_max_model_calls) if i.planner == "model" else agent.RulePlanner()
        i.status = "running"
    try:
        def on_step(state):  # each step is committed so the page can show real progress
            with session_scope() as db2:
                x = db2.get(Investigation, inv_id)
                x.state = json.loads(json.dumps(state, default=str))

        final = agent.investigate(inv, planner, get_settings().agent_max_steps, on_step)
        with session_scope() as db:
            x = db.get(Investigation, inv_id)
            x.state, x.status = json.loads(json.dumps(final, default=str)), "succeeded"
    except Exception as e:  # noqa: BLE001
        with session_scope() as db:
            x = db.get(Investigation, inv_id)
            x.status = "failed"
            x.state = {**(x.state or {}), "error": f"{type(e).__name__}"}


@app.post("/api/ws/{ws_id}/investigations")
def start_investigation(b: InvestigationIn, c: Ctx = Depends(analyst)):
    """Planner 'auto' uses the model only in assisted or bounded mode with a configured provider; otherwise rules."""
    demo_guard(c, "run")
    ds = service.get_dataset(c.db, c.ws.id, b.dataset_id)
    can_model = c.ws.mode != "offline" and llm.get_client().status()["available"]
    if b.planner == "model" and not can_model:
        raise HTTPException(409, "the model planner is unavailable: the workspace is offline or no provider is configured")
    planner = "model" if (b.planner != "rules" and can_model) else "rules"
    i = Investigation(workspace_id=c.ws.id, version_id=ds.active_version_id, objective=b.objective.strip(), planner=planner, created_by=c.user.id, state={"seed": b.seed, "steps": []})
    c.db.add(i)
    c.db.commit()
    if get_settings().sync_runs:
        run_investigation(i.id)
    else:
        import threading
        threading.Thread(target=run_investigation, args=(i.id,), daemon=True).start()
    c.db.expire_all()
    return {"id": i.id, "planner": planner, "status": c.db.get(Investigation, i.id).status}


@app.get("/api/ws/{ws_id}/investigations")
def list_investigations(c: Ctx = Depends(viewer)):
    rows = c.db.scalars(select(Investigation).where(Investigation.workspace_id == c.ws.id).order_by(Investigation.created_at.desc()).limit(50)).all()
    return [{"id": i.id, "objective": i.objective, "planner": i.planner, "status": i.status, "created_at": i.created_at.isoformat(),
             "decision": ((i.state or {}).get("recommendation") or {}).get("decision"), "steps": len((i.state or {}).get("steps", []))} for i in rows]


@app.get("/api/ws/{ws_id}/investigations/{inv_id}")
def read_investigation(inv_id: str, c: Ctx = Depends(viewer)):
    i = c.db.scalar(select(Investigation).where(Investigation.id == inv_id, Investigation.workspace_id == c.ws.id))
    if not i:
        raise HTTPException(404, "not found")
    return inv_json(i, c.presenter)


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
