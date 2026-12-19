"""Database-backed operations. Every query is scoped by workspace_id; callers pass an authorised workspace."""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import demo, engine, ingest
from .config import get_settings
from .ingest import Ev
from .models import (
    Action,
    Approval,
    Dataset,
    DatasetVersion,
    Event,
    Membership,
    ReviewedModel,
    ReviewEntry,
    RowIssue,
    Scenario,
    SourceFile,
    User,
    Workspace,
    now,
)
from .security import hash_token, new_token, stable_hash


class Refused(Exception):
    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


ACTION_KINDS = {"save_scenario", "set_reviewed_model", "record_finding", "adopt_proposal", "apply_correction"}
REVERSIBLE = {"save_scenario", "set_reviewed_model", "apply_correction"}
DEFAULT_POLICY = {"allowlist": ["save_scenario"], "approved_policies": ["reduce_rework_wait", "cap_rework_wait"]}


# ------------------------------------------------------------ identity
def create_user(db: Session, name: str, is_demo: bool = False) -> tuple[User, str]:
    tok = new_token()
    st = get_settings()
    u = User(name=name[:120], token_hash=hash_token(tok), is_demo=is_demo,
             token_expires_at=now() + timedelta(hours=st.demo_ttl_hours if is_demo else st.token_ttl_hours))
    db.add(u)
    db.flush()
    return u, tok


def create_workspace(db: Session, name: str, kind: str, owner: User, role: str = "admin") -> Workspace:
    ws = Workspace(name=name[:120], kind=kind, secret=secrets.token_hex(24), policy=dict(DEFAULT_POLICY))
    if kind == "demo":
        ws.expires_at = now() + timedelta(hours=get_settings().demo_ttl_hours)
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=owner.id, workspace_id=ws.id, role=role))
    db.flush()
    return ws


def log_review(db: Session, ws_id: str, kind: str, ref: str, user: User, note: str = ""):
    db.add(ReviewEntry(workspace_id=ws_id, kind=kind, ref=ref, actor_id=user.id, actor_name=user.name, note=note[:400]))


# ------------------------------------------------------------ sources
def store_source(db: Session, ws: Workspace, user: User, filename: str, kind: str, data: bytes, origin: dict | None = None) -> SourceFile:
    s = get_settings()
    if len(data) > s.max_upload_bytes:
        raise Refused(f"file is larger than {s.max_upload_bytes} bytes", 413)
    cols, rows = parse(kind, data)
    sha = hashlib.sha256(data).hexdigest()
    d = Path(s.data_dir) / "originals" / ws.id
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{sha}.{kind}"
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)  # write-then-rename: an interrupted write never leaves a half original
    tmp.replace(path)
    safe = "".join(c for c in Path(filename).name if c.isalnum() or c in "._- ")[:120] or f"source.{kind}"
    sf = SourceFile(workspace_id=ws.id, filename=safe, kind=kind, sha256=sha, size_bytes=len(data), stored_path=str(path),
                    columns=cols, row_count=len(rows), origin=origin or {}, created_by=user.id)
    db.add(sf)
    db.flush()
    return sf


def parse(kind: str, data: bytes) -> tuple[list[str], list[dict]]:
    mx = get_settings().max_rows
    try:
        if kind == "csv":
            return ingest.parse_csv(data, mx)
        if kind == "xes":
            return ingest.parse_xes(data, mx)
        if kind == "sql":  # stored snapshot: JSON lines
            rows = [json.loads(line) for line in data.decode().splitlines() if line]
            return (list(rows[0]) if rows else []), rows
    except ingest.SourceError as e:
        raise Refused(str(e), 422) from e
    raise Refused("unsupported source kind", 415)


def load_rows(sf: SourceFile) -> tuple[list[str], list[dict]]:
    p = Path(sf.stored_path)
    if not p.is_file():
        raise Refused("the stored original is missing", 409)
    return parse(sf.kind, p.read_bytes())


def get_source(db: Session, ws_id: str, source_id: str) -> SourceFile:
    sf = db.scalar(select(SourceFile).where(SourceFile.id == source_id, SourceFile.workspace_id == ws_id))
    if not sf:
        raise Refused("not found", 404)
    return sf


def preview(db: Session, ws: Workspace, sf: SourceFile, mapping: dict, corrections: list | None = None) -> dict:
    cols, rows = load_rows(sf)
    errs = ingest.validate_mapping(mapping, cols)
    if errs:
        return {"mapping_errors": errs}
    p = ingest.process_rows(rows, mapping, corrections or [], ws.secret, get_settings().max_field_chars)
    a = engine.analyze(p.events, mapping.get("end_activities") or [])
    return {
        "mapping_errors": [], "stats": p.stats, "content_hash": p.content_hash,
        "issues": [i.__dict__ for i in p.issues[:50]],
        "cases": a["cases"], "end_activities": a["end_activities"], "end_activities_assumed": a["end_activities_assumed"],
        "activities": [n["id"] for n in a["nodes"]],
        "sample_events": [{"case": e.case_alias, "activity": e.activity, "lifecycle": e.lifecycle, "ts_utc": e.ts.isoformat(), "tz": e.tz,
                           "resource": e.resource_alias, "row_no": e.row_no} for e in p.events[:8]],
    }


# ------------------------------------------------------------ datasets
def _write_version(db: Session, ws: Workspace, ds: Dataset, user: User, mapping: dict, corrections: list) -> DatasetVersion:
    sf = db.get(SourceFile, ds.source_file_id)
    cols, rows = load_rows(sf)
    errs = ingest.validate_mapping(mapping, cols)
    if errs:
        raise Refused("; ".join(errs), 422)
    p = ingest.process_rows(rows, mapping, corrections, ws.secret, get_settings().max_field_chars)
    last = db.scalar(select(DatasetVersion.version_no).where(DatasetVersion.dataset_id == ds.id).order_by(DatasetVersion.version_no.desc()))
    v = DatasetVersion(dataset_id=ds.id, workspace_id=ws.id, version_no=(last or 0) + 1, mapping=mapping, corrections=corrections,
                       content_hash=p.content_hash, stats=p.stats, created_by=user.id)
    db.add(v)
    db.flush()
    db.bulk_save_objects([
        Event(version_id=v.id, workspace_id=ws.id, event_id=e.event_id, case_id=e.case_id, case_alias=e.case_alias, activity=e.activity,
              lifecycle=e.lifecycle, ts_utc=e.ts, tz=e.tz, resource_alias=e.resource_alias, attrs=e.attrs, row_no=e.row_no, seq=e.seq,
              quarantined=e.quarantined) for e in p.events])
    db.bulk_save_objects([
        RowIssue(version_id=v.id, workspace_id=ws.id, row_no=i.row_no, disposition=i.disposition, reason=i.reason, detail=i.detail,
                 case_alias=i.case_alias, event_id=i.event_id) for i in p.issues])
    activate(db, ws, ds, v)
    return v


def activate(db: Session, ws: Workspace, ds: Dataset, v: DatasetVersion):
    t = now()
    if ds.active_version_id and ds.active_version_id != v.id:
        old = db.get(DatasetVersion, ds.active_version_id)
        if old:
            old.valid_to = t
    v.valid_from, v.valid_to = t, None
    ds.active_version_id = v.id
    db.flush()
    recheck_actions(db, ws, "data changed")


def create_dataset(db: Session, ws: Workspace, user: User, sf: SourceFile, mapping: dict, name: str, period: str = "baseline") -> tuple[Dataset, DatasetVersion]:
    if period not in ("baseline", "followup"):
        raise Refused("period must be baseline or followup", 422)
    ds = Dataset(workspace_id=ws.id, name=name[:120] or sf.filename, period=period, source_file_id=sf.id)
    db.add(ds)
    db.flush()
    v = _write_version(db, ws, ds, user, mapping, [])
    return ds, v


def get_dataset(db: Session, ws_id: str, ds_id: str) -> Dataset:
    ds = db.scalar(select(Dataset).where(Dataset.id == ds_id, Dataset.workspace_id == ws_id))
    if not ds:
        raise Refused("not found", 404)
    return ds


def reprocess(db: Session, ws: Workspace, ds: Dataset, user: User, add_correction: dict | None = None) -> DatasetVersion:
    cur = db.get(DatasetVersion, ds.active_version_id)
    corr = list(cur.corrections)
    if add_correction:
        if add_correction.get("kind") not in ("tie_order", "drop_row"):
            raise Refused("unknown correction kind", 422)
        corr.append(add_correction)
    return _write_version(db, ws, ds, user, cur.mapping, corr)


def revert(db: Session, ws: Workspace, ds: Dataset, version_id: str) -> DatasetVersion:
    v = db.scalar(select(DatasetVersion).where(DatasetVersion.id == version_id, DatasetVersion.dataset_id == ds.id))
    if not v:
        raise Refused("not found", 404)
    activate(db, ws, ds, v)
    return v


def events_for(db: Session, ws_id: str, version_id: str) -> list[Ev]:
    rows = db.scalars(select(Event).where(Event.version_id == version_id, Event.workspace_id == ws_id)).all()
    return [Ev(r.event_id, r.case_id, r.case_alias, r.activity, r.lifecycle, r.ts_utc, r.tz, r.resource_alias, r.attrs or {}, r.row_no, r.seq, r.quarantined) for r in rows]


def active_model(db: Session, ws_id: str) -> ReviewedModel | None:
    return db.scalar(select(ReviewedModel).where(ReviewedModel.workspace_id == ws_id, ReviewedModel.active.is_(True)))


def set_model(db: Session, ws: Workspace, user: User, spec: dict) -> ReviewedModel:
    errs = engine.validate_model_spec(spec)
    if errs:
        raise Refused("; ".join(errs), 422)
    last = 0
    for m in db.scalars(select(ReviewedModel).where(ReviewedModel.workspace_id == ws.id)).all():
        m.active = False
        last = max(last, m.version_no)
    m = ReviewedModel(workspace_id=ws.id, version_no=last + 1, spec=spec, reviewed_by=user.id)
    db.add(m)
    db.flush()
    return m


# ------------------------------------------------------------ actions and approvals
def state_hash(db: Session, ws_id: str) -> str:
    vs = sorted(h for h in db.scalars(select(DatasetVersion.content_hash).join(Dataset, Dataset.active_version_id == DatasetVersion.id).where(Dataset.workspace_id == ws_id)).all())
    m = active_model(db, ws_id)
    return stable_hash({"versions": vs, "model": m.id if m else None})


def action_hash(db: Session, a: Action) -> str:
    return stable_hash({"state": state_hash(db, a.workspace_id), "kind": a.kind, "payload": a.payload})


def _diff(db: Session, ws: Workspace, kind: str, payload: dict) -> dict:
    if kind == "save_scenario":
        prev = db.scalar(select(Scenario).where(Scenario.workspace_id == ws.id, Scenario.name == payload.get("name", "")).order_by(Scenario.version_no.desc()))
        return {"target": f"scenario '{payload.get('name')}'", "before": prev.policy if prev else None, "after": payload.get("policy")}
    if kind == "set_reviewed_model":
        m = active_model(db, ws.id)
        return {"target": "reviewed model", "before": m.spec if m else None, "after": payload.get("spec")}
    if kind == "apply_correction":
        ds = get_dataset(db, ws.id, payload.get("dataset_id", ""))
        cur = db.get(DatasetVersion, ds.active_version_id)
        pv = preview(db, ws, db.get(SourceFile, ds.source_file_id), cur.mapping, list(cur.corrections) + [payload.get("correction", {})])
        return {"target": f"dataset '{ds.name}' (new version; revertible)", "before": {k: cur.stats.get(k) for k in ("events_accepted", "rows_rejected", "cases_quarantined")},
                "after": {k: pv["stats"].get(k) for k in ("events_accepted", "rows_rejected", "cases_quarantined")}}
    return {"target": kind.replace("_", " "), "before": None, "after": payload}


def propose(db: Session, ws: Workspace, user: User, kind: str, payload: dict, origin: str = "human", note: str = "") -> Action:
    if kind not in ACTION_KINDS:
        raise Refused(f"action '{kind}' is not available", 422)
    if origin == "ask_panel" and ws.mode == "offline":
        raise Refused("the Ask panel cannot propose changes in offline mode", 409)
    if kind == "save_scenario":
        pol = payload.get("policy") or {}
        if pol.get("kind") not in (ws.policy or {}).get("approved_policies", []):
            raise Refused("this policy is not on the workspace's approved list", 422)
        if not str(payload.get("name", "")).strip():
            raise Refused("scenario needs a name", 422)
    if kind == "set_reviewed_model":
        errs = engine.validate_model_spec(payload.get("spec") or {})
        if errs:
            raise Refused("; ".join(errs), 422)
    a = Action(workspace_id=ws.id, kind=kind, payload=payload, diff=_diff(db, ws, kind, payload), input_hash="", origin=origin, proposed_by=user.id, note=note[:300])
    db.add(a)
    db.flush()
    a.input_hash = action_hash(db, a)
    if ws.mode == "bounded" and kind in (ws.policy or {}).get("allowlist", []) and kind in REVERSIBLE:
        _apply(db, ws, a, user)
        a.origin = "policy" if origin == "human" else origin
        log_review(db, ws.id, "auto_applied", a.id, user, f"{kind} applied under bounded-automation allowlist")
    return a


def get_action(db: Session, ws_id: str, action_id: str) -> Action:
    a = db.scalar(select(Action).where(Action.id == action_id, Action.workspace_id == ws_id))
    if not a:
        raise Refused("not found", 404)
    return a


def approve(db: Session, ws: Workspace, a: Action, reviewer: User, ttl_minutes: int | None = None) -> Approval:
    if a.status != "proposed":
        raise Refused(f"action is {a.status}", 409)
    if action_hash(db, a) != a.input_hash:
        a.status = "invalidated"
        raise Refused("the data changed since this was proposed; propose it again", 409)
    if a.proposed_by == reviewer.id and ws.kind != "demo":
        raise Refused("the proposer cannot approve their own change", 403)
    ap = Approval(action_id=a.id, workspace_id=ws.id, reviewer_id=reviewer.id, action_kind=a.kind, input_hash=a.input_hash,
                  expires_at=now() + timedelta(minutes=ttl_minutes if ttl_minutes is not None else get_settings().approval_ttl_minutes))
    db.add(ap)
    a.status = "approved"
    note = "approved" + (" (self-approval, demo workspace)" if a.proposed_by == reviewer.id else "")
    log_review(db, ws.id, "approval", a.id, reviewer, f"{note}: {a.kind}; bound to input {a.input_hash[:12]}")
    db.flush()
    return ap


def _aware(dt):
    from datetime import timezone
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def apply_action(db: Session, ws: Workspace, a: Action, user: User):
    if a.status != "approved":
        raise Refused(f"action is {a.status}; it needs a valid approval", 409)
    ap = db.scalar(select(Approval).where(Approval.action_id == a.id, Approval.valid.is_(True)).order_by(Approval.created_at.desc()))
    if not ap or ap.action_kind != a.kind:
        raise Refused("no valid approval", 409)
    if _aware(ap.expires_at) < now():
        ap.valid, ap.invalid_reason, a.status = False, "expired", "expired"
        db.flush()
        raise Refused("the approval expired", 409)
    if action_hash(db, a) != ap.input_hash:
        ap.valid, ap.invalid_reason, a.status = False, "input changed", "invalidated"
        db.flush()
        raise Refused("the data changed after approval; the approval no longer applies", 409)
    _apply(db, ws, a, user)
    log_review(db, ws.id, "applied", a.id, user, a.kind)


def _apply(db: Session, ws: Workspace, a: Action, user: User):
    p = a.payload
    if a.kind == "save_scenario":
        last = db.scalar(select(Scenario.version_no).where(Scenario.workspace_id == ws.id, Scenario.name == p["name"]).order_by(Scenario.version_no.desc()))
        sc = Scenario(workspace_id=ws.id, name=p["name"][:120], version_no=(last or 0) + 1, policy=p["policy"], created_by=user.id)
        db.add(sc)
        db.flush()
        a.undo = {"scenario_id": sc.id}
    elif a.kind == "set_reviewed_model":
        prev = active_model(db, ws.id)
        m = set_model(db, ws, user, p["spec"])
        a.undo = {"previous_model_id": prev.id if prev else None, "model_id": m.id}
    elif a.kind == "apply_correction":
        ds = get_dataset(db, ws.id, p["dataset_id"])
        prev = ds.active_version_id
        a.status = "applied"  # set before activation so the recheck does not touch this action
        v = reprocess(db, ws, ds, user, p["correction"])
        a.undo = {"dataset_id": ds.id, "previous_version_id": prev, "version_id": v.id}
    elif a.kind == "record_finding":
        if p.get("finding") not in ("verified_noncompliance", "logging_gap", "accepted_exception"):
            raise Refused("unknown finding", 422)
        log_review(db, ws.id, "finding", str(p.get("ref", ""))[:64], user, f"{p['finding']}: {p.get('note', '')}")
    elif a.kind == "adopt_proposal":
        log_review(db, ws.id, "proposal_adopted", str(p.get("proposal_id", ""))[:64], user, str(p.get("note", "")))
    a.status = "applied"
    db.flush()


def undo_action(db: Session, ws: Workspace, a: Action, user: User):
    if a.status != "applied" or a.kind not in REVERSIBLE or not a.undo:
        raise Refused("this action cannot be undone", 409)
    u = a.undo
    if a.kind == "save_scenario":
        db.execute(delete(Scenario).where(Scenario.id == u["scenario_id"], Scenario.workspace_id == ws.id))
    elif a.kind == "set_reviewed_model":
        for m in db.scalars(select(ReviewedModel).where(ReviewedModel.workspace_id == ws.id)).all():
            m.active = m.id == u["previous_model_id"]
    elif a.kind == "apply_correction":
        revert(db, ws, get_dataset(db, ws.id, u["dataset_id"]), u["previous_version_id"])
    a.status = "undone"
    log_review(db, ws.id, "undone", a.id, user, a.kind)
    db.flush()


def recheck_actions(db: Session, ws: Workspace, reason: str) -> int:
    """Called when data, model or mode changes: pending actions are re-validated against the current input."""
    n = 0
    for a in db.scalars(select(Action).where(Action.workspace_id == ws.id, Action.status.in_(("proposed", "approved")))).all():
        stale = action_hash(db, a) != a.input_hash
        blocked = a.origin == "ask_panel" and ws.mode == "offline"
        if stale or blocked:
            a.status = "invalidated"
            a.note = (a.note + f" [invalidated: {reason if stale else 'not permitted in offline mode'}]")[:300]
            for ap in db.scalars(select(Approval).where(Approval.action_id == a.id, Approval.valid.is_(True))).all():
                ap.valid, ap.invalid_reason = False, reason
            n += 1
    db.flush()
    return n


# ------------------------------------------------------------ demo
def seed_demo(db: Session, ws: Workspace, user: User, seed: int = 20261219) -> Dataset:
    """Loads the synthetic fixture through the ordinary import path. Refuses any non-demo workspace."""
    if ws.kind != "demo":
        raise Refused("sample data can only be loaded into a demo workspace", 403)
    sf = store_source(db, ws, user, "synthetic_orders.csv", "csv", demo.generate_orders_csv(seed=seed).encode(), {"synthetic": True, "seed": seed})
    ds, _ = create_dataset(db, ws, user, sf, dict(demo.DEMO_MAPPING), "Orders, Sep 2026 (synthetic)")
    set_model(db, ws, user, demo.DEMO_MODEL)
    log_review(db, ws.id, "model_reviewed", "demo", user, "Demo reviewed model loaded with the sample (synthetic)")
    return ds


def seed_followup(db: Session, ws: Workspace, user: User, extra_hours: float = 30.0, seed: int = 99) -> Dataset:
    if ws.kind != "demo":
        raise Refused("sample data can only be loaded into a demo workspace", 403)
    csv_text = demo.generate_orders_csv(seed=seed, extra_hours=extra_hours, start="2026-10-01T08:00:00", prefix="ORF")
    sf = store_source(db, ws, user, "synthetic_orders_followup.csv", "csv", csv_text.encode(), {"synthetic": True, "seed": seed, "extra_hours": extra_hours})
    ds, _ = create_dataset(db, ws, user, sf, dict(demo.DEMO_MAPPING), "Orders, Oct 2026 after change (synthetic)", "followup")
    return ds


def wipe_workspace_data(db: Session, ws: Workspace):
    from .models import Investigation, ProjectionRecord, Run
    for model in (Investigation, ProjectionRecord, Scenario, Approval, Action, ReviewEntry, Run, ReviewedModel, RowIssue, Event, DatasetVersion, Dataset, SourceFile):
        db.execute(delete(model).where(model.workspace_id == ws.id))
    db.flush()
    import shutil
    shutil.rmtree(Path(get_settings().data_dir) / "originals" / ws.id, ignore_errors=True)  # stored originals go with the data
