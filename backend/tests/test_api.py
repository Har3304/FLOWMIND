"""API, permission, recovery, approval and provider tests. Expected numbers are specification literals."""
import io
import json

import httpx
import pytest
from conftest import auth

from flowmind import demo


def member(client, d, role):
    r = client.post(d["base"] + "/members", json={"name": role, "role": role}, headers=d["h"]).json()
    return auth(r["token"])


def fresh(client, d, name="Ops"):
    w = client.post("/api/workspaces", json={"name": name}, headers=d["h"]).json()
    return f"/api/ws/{w['id']}", w


def test_surface_import_to_report(client, demo_ws):
    d = demo_ws
    run = client.get(f"{d['base']}/runs/{d['run_id']}", headers=d["h"]).json()
    assert run["status"] == "succeeded" and [s["status"] for s in run["steps"]] == ["done"] * 7
    res = run["result"]
    a, s = res["analysis"], res["simulation"]
    assert a["cases"]["completed"]["value"] == 100 and a["rework"]["affected_cases"]["value"] == 20
    assert a["rework"]["affected_share"]["value"] == pytest.approx(0.2) and a["rework"]["activity_events"]["value"] == 120
    assert a["rework"]["extra_case_hours"]["value"] == pytest.approx(960.0)
    assert s["modeled_reduction_case_hours"] == {"kind": "estimated", "value": pytest.approx(480.0), "unit": "case-hours", "source": "observed - modeled"}
    assert s["observed_extra_case_hours"]["value"] == pytest.approx(960.0) and s["mandatory_steps_kept"]["Approve"] is True
    assert sum(s["histogram"]["a"]) == 100 and sum(s["histogram"]["b"]) == 100
    assert res["conformance"]["conforming_cases"]["value"] == 80 and res["conformance"]["cross_check"]["costs_agree"] is not False  # True with r4pm installed, None without
    assert all(c["passed"] for c in res["validation"]["checks"]) and len(res["validation"]["checks"]) >= 10
    assert len(res["trace"]) == 7 and all({"role", "decision", "tool", "params", "result", "evidence", "duration_ms", "cost_usd", "run_id"} <= set(t) for t in res["trace"])
    assert res["proposals"]["model_calls"] == 0 and res["proposals"]["interpretation"] is None  # offline: no model call
    # variant drilldown -> anonymised case trace
    v = next(x for x in a["variants"] if x["has_rework"])
    case = next(p["case"] for p in a["per_case"] if p["variant"] == v["id"])
    tr = client.get(f"{d['base']}/runs/{d['run_id']}/cases/{case}", headers=d["h"]).json()
    assert [e["activity"] for e in tr["events"]].count("Approve") == 2 and "ORD-" not in json.dumps(tr)
    # exports agree with the same typed dataset
    html = client.get(f"{d['base']}/runs/{d['run_id']}/export?format=html", headers=d["h"]).text
    assert "960" in html and "480" in html and "ESTIMATED" in html and "not labour hours" in html
    csv_ = client.get(f"{d['base']}/runs/{d['run_id']}/export?format=csv", headers=d["h"]).text
    assert "Approve,Verify,20,20" in csv_ and "Verify,Approve,120,100" in csv_
    assert "ORD-" not in json.dumps(res) and "approver" not in json.dumps(res)


def test_guessing_ids_and_tenant_isolation(client, demo_ws):
    d = demo_ws
    other = client.post("/api/demo/session").json()
    oh = auth(other["token"])
    for path in [f"/runs/{d['run_id']}", f"/runs/{d['run_id']}/export?format=html", f"/runs/{d['run_id']}/events.json", f"/runs/{d['run_id']}/events", "/runs", "/datasets", "/actions", "/reviews", ""]:
        assert client.get(d["base"] + path, headers=oh).status_code == 404, path
    # a real ID from another tenant, requested through the attacker's own workspace
    ob = f"/api/ws/{other['workspace_id']}"
    assert client.get(f"{ob}/runs/{d['run_id']}", headers=oh).status_code == 404
    assert client.get(f"{ob}/runs/{d['run_id']}/export?format=json", headers=oh).status_code == 404
    assert client.post(f"{ob}/runs", json={"dataset_id": d["dataset_id"]}, headers=oh).status_code == 404
    assert client.post(f"{ob}/ask", json={"run_id": d["run_id"], "intent": "why_costly"}, headers=oh).status_code == 404
    assert client.get(d["base"] + "/runs").status_code == 401
    assert client.get(d["base"] + "/runs", headers=auth("fm_guess")).status_code == 401


def test_roles_and_presenter_redaction(client, demo_ws):
    d = demo_ws
    vh, ph = member(client, d, "viewer"), member(client, d, "presenter")
    assert client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"]}, headers=vh).status_code == 403
    assert client.get(f"{d['base']}/runs/{d['run_id']}/export?format=json", headers=vh).status_code == 403
    assert client.get(f"{d['base']}/runs/{d['run_id']}/export?format=html", headers=vh).status_code == 200
    assert client.patch(d["base"], json={"mode": "bounded"}, headers=vh).status_code == 403
    full = client.get(f"{d['base']}/runs/{d['run_id']}", headers=d["h"]).json()["result"]
    pres = client.get(f"{d['base']}/runs/{d['run_id']}", headers=ph).json()["result"]
    blob = json.dumps(pres)
    alias = full["analysis"]["per_case"][0]["case"]
    assert pres["presenter_view"] and alias not in blob and "attrs" not in blob and pres["analysis"]["per_case"][0]["case"] == "Case 1"
    assert pres["analysis"]["rework"]["extra_case_hours"]["value"] == pytest.approx(960.0)
    assert client.get(f"{d['base']}/datasets/{d['dataset_id']}/issues", headers=ph).status_code == 403
    assert client.get(f"{d['base']}/runs/{d['run_id']}/cases/{alias}", headers=ph).status_code == 404  # real alias refused
    tr = client.get(f"{d['base']}/runs/{d['run_id']}/cases/Case 1", headers=ph).json()
    assert "ts" not in tr["events"][0] and "resource" not in tr["events"][0] and tr["events"][0]["offset_h"] == 0
    # any role can opt in to the same redaction for a presentation
    opt = client.get(f"{d['base']}/runs/{d['run_id']}", headers={**d["h"], "X-Flowmind-View": "presenter"}).json()["result"]
    assert opt["presenter_view"] and alias not in json.dumps(opt)


def test_fresh_workspace_is_empty_and_never_seeded(client, demo_ws):
    base, w = fresh(client, demo_ws)
    assert w["kind"] == "standard"
    assert client.get(base + "/datasets", headers=demo_ws["h"]).json() == [] and client.get(base + "/runs", headers=demo_ws["h"]).json() == []
    assert client.post(base + "/demo/reset", headers=demo_ws["h"]).status_code == 403
    assert client.post(base + "/demo/followup", json={}, headers=demo_ws["h"]).status_code == 403


def upload(client, base, h, text, name="orders.csv"):
    return client.post(base + "/sources", files={"file": (name, io.BytesIO(text.encode() if isinstance(text, str) else text), "text/csv")}, headers=h)


def test_real_input_path_and_changed_input(client, demo_ws):
    base, _ = fresh(client, demo_ws)
    h = demo_ws["h"]
    s = upload(client, base, h, demo.generate_orders_csv(seed=5, n_orders=40, n_rework=4, extra_hours=12, incomplete=3)).json()
    m = s["suggested_mapping"]["value"]
    assert m["case"] == "order_id" and m["activity"] == "step" and m["timestamp"] == "event_time" and s["suggested_mapping"]["kind"] == "model_suggestion"
    m.update(end_activities=["Close"], attributes=["region"])
    pv = client.post(f"{base}/sources/{s['id']}/preview", json=m, headers=h).json()
    assert pv["cases"]["completed"]["value"] == 40 and pv["cases"]["incomplete"]["value"] == 3
    ds = client.post(base + "/datasets", json={"source_id": s["id"], "mapping": m, "name": "mine"}, headers={**h, "Idempotency-Key": "abcdefgh1"}).json()
    again = client.post(base + "/datasets", json={"source_id": s["id"], "mapping": m, "name": "mine"}, headers={**h, "Idempotency-Key": "abcdefgh1"}).json()
    assert again["id"] == ds["id"] and len(client.get(base + "/datasets", headers=h).json()) == 1
    r = client.post(base + "/runs", json={"dataset_id": ds["id"], "policy": {"kind": "reduce_rework_wait", "fraction": 0.25}}, headers=h).json()
    res = client.get(f"{base}/runs/{r['run_id']}", headers=h).json()["result"]
    assert res["analysis"]["rework"]["extra_case_hours"]["value"] == pytest.approx(48.0)
    assert res["simulation"]["modeled_reduction_case_hours"]["value"] == pytest.approx(12.0)
    assert res["conformance"]["skipped"] is True  # no reviewed model in a fresh workspace: stated, not invented
    assert res["analysis"]["cases"]["incomplete"]["value"] == 3 and len(res["analysis"]["per_case"]) == 40
    bad = client.post(base + "/runs", json={"dataset_id": ds["id"], "policy": {"kind": "skip_activity", "activity": "Approve"}}, headers=h).json()
    failed = client.get(f"{base}/runs/{bad['run_id']}", headers=h).json()
    assert failed["status"] == "failed" and "mandatory step" in failed["error"]


def test_upload_limits_and_malicious_files(client, demo_ws, monkeypatch):
    base, _ = fresh(client, demo_ws)
    h = demo_ws["h"]
    assert upload(client, base, h, "x", "evil.exe").status_code == 415
    bomb = '<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aa">]><log><trace><event><string key="concept:name" value="&a;"/></event></trace></log>'
    assert upload(client, base, h, bomb, "a.xes").status_code == 422
    assert upload(client, base, h, b"\xff\xfe\x00bad", "a.csv").status_code == 422
    from flowmind import config
    monkeypatch.setattr(config.get_settings(), "max_upload_bytes", 50)
    assert upload(client, base, h, "a,b\n" + "1,2\n" * 100).status_code == 413


def test_sql_source_read_only(client, demo_ws, tmp_path):
    import sqlite3
    base, _ = fresh(client, demo_ws)
    db = tmp_path / "erp.db"
    con = sqlite3.connect(db)
    con.execute("create table ev(order_id, step, event_time)")
    con.executemany("insert into ev values (?,?,?)", [("1", "A", "2026-01-01T10:00:00"), ("1", "Close", "2026-01-01T12:00:00")])
    con.commit()
    con.close()
    s = client.post(base + "/sources/sql", json={"url": f"sqlite:///{db}", "table": "ev"}, headers=demo_ws["h"])
    assert s.status_code == 200 and s.json()["row_count"] == 2 and s.json()["kind"] == "sql"
    assert client.post(base + "/sources/sql", json={"url": f"sqlite:///{db}", "table": "ev; drop table ev"}, headers=demo_ws["h"]).status_code == 422
    assert client.post(base + "/sources/sql", json={"url": "sqlite:////etc/passwd", "table": "ev"}, headers=demo_ws["h"]).status_code == 422


def test_step_mode_cancel_resume_and_event_dedup(client, demo_ws):
    d = demo_ws
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}, "step_mode": True}, headers=d["h"]).json()
    rid = r["run_id"]
    assert r["status"] == "paused"
    for _ in range(2):
        st = client.post(f"{d['base']}/runs/{rid}/step", headers=d["h"]).json()
    assert [s["status"] for s in st["steps"]][:3] == ["done", "done", "pending"] and st["status"] == "paused"
    part = client.get(f"{d['base']}/runs/{rid}", headers=d["h"]).json()["result"]
    assert part["partial"] and set(part["steps_done"]) == {"event_mapping", "process_discovery"}
    ev = client.get(f"{d['base']}/runs/{rid}/events.json", headers=d["h"]).json()
    seqs = [e["seq"] for e in ev]
    assert seqs == sorted(set(seqs)) and seqs[0] == 1
    later = client.get(f"{d['base']}/runs/{rid}/events.json?after={seqs[2]}", headers=d["h"]).json()
    assert [e["seq"] for e in later] == seqs[3:]  # reconnect: nothing repeated, nothing lost
    # simulate a crash mid-run, then replay from checkpoints
    from flowmind import runs
    from flowmind.db import session_scope
    from flowmind.models import Run, RunStep
    with session_scope() as db:
        db.get(Run, rid).status = "running"
        before = {s.name: s.duration_ms for s in db.query(RunStep).filter_by(run_id=rid)}
    runs.mark_interrupted()
    assert client.get(f"{d['base']}/runs/{rid}", headers=d["h"]).json()["status"] == "interrupted"
    assert client.post(f"{d['base']}/runs/{rid}/resume", headers=d["h"]).status_code == 200
    done = client.get(f"{d['base']}/runs/{rid}", headers=d["h"]).json()
    assert done["status"] == "succeeded" and done["result"]["simulation"]["modeled_reduction_case_hours"]["value"] == pytest.approx(480.0)
    with session_scope() as db:
        after = {s.name: s.duration_ms for s in db.query(RunStep).filter_by(run_id=rid)}
    assert all(after[k] == v for k, v in before.items())  # checkpointed steps were not recomputed
    sse = client.get(f"{d['base']}/runs/{rid}/events", headers={**d["h"], "Last-Event-ID": str(seqs[-1])}).text
    assert f"id: {seqs[-1]}\n" not in sse and "run_succeeded" in sse
    # cancel a paused run
    r2 = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "step_mode": True}, headers=d["h"]).json()
    assert client.post(f"{d['base']}/runs/{r2['run_id']}/cancel", headers=d["h"]).json()["status"] == "cancelled"
    assert client.post(f"{d['base']}/runs/{r2['run_id']}/step", headers=d["h"]).status_code == 409


def test_approval_bound_to_input_and_invalidated_by_data_change(client, demo_ws):
    d = demo_ws
    h = d["h"]
    a = client.post(d["base"] + "/actions", json={"kind": "save_scenario", "payload": {"name": "Half", "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}}, headers=h).json()
    assert a["status"] == "proposed" and a["diff"]["before"] is None and a["diff"]["after"]["fraction"] == 0.5
    assert client.post(f"{d['base']}/actions/{a['id']}/apply", headers=h).status_code == 409  # no approval yet
    ap = client.post(f"{d['base']}/actions/{a['id']}/approve", headers=h).json()
    assert ap["approval"]["input_hash"] == a["input_hash"] and ap["approval"]["valid"]
    assert client.post(f"{d['base']}/actions/{a['id']}/apply", headers=h).json()["status"] == "applied"
    assert len(client.get(d["base"] + "/scenarios", headers=h).json()) == 1
    assert client.post(f"{d['base']}/actions/{a['id']}/undo", headers=h).json()["status"] == "undone"
    assert client.get(d["base"] + "/scenarios", headers=h).json() == []
    # approve, then the evidence changes: the approval must stop applying
    b = client.post(d["base"] + "/actions", json={"kind": "record_finding", "payload": {"ref": "V-x", "finding": "logging_gap", "note": "n"}}, headers=h).json()
    client.post(f"{d['base']}/actions/{b['id']}/approve", headers=h)
    client.post(d["base"] + "/demo/followup", json={}, headers=h)  # new dataset version becomes active
    r = client.post(f"{d['base']}/actions/{b['id']}/apply", headers=h)
    assert r.status_code == 409
    got = next(x for x in client.get(d["base"] + "/actions", headers=h).json() if x["id"] == b["id"])
    assert got["status"] == "invalidated" and got["approval"]["valid"] is False and got["approval"]["invalid_reason"] == "data changed"
    old = client.get(f"{d['base']}/runs/{d['run_id']}", headers=h).json()
    assert old["status"] == "succeeded" and old["result"]["analysis"]["rework"]["extra_case_hours"]["value"] == pytest.approx(960.0)  # validated work preserved
    assert any(e["kind"] == "approval" for e in client.get(d["base"] + "/reviews", headers=h).json())
    assert client.post(d["base"] + "/actions", json={"kind": "save_scenario", "payload": {"name": "x", "policy": {"kind": "skip_activity", "activity": "Approve"}}}, headers=h).status_code == 422
    assert client.post(d["base"] + "/actions", json={"kind": "delete_everything", "payload": {}}, headers=h).status_code == 422


def test_approval_expiry_and_separation_of_duties(client, demo_ws, monkeypatch):
    base, _ = fresh(client, demo_ws)
    h = demo_ws["h"]
    a = client.post(base + "/actions", json={"kind": "record_finding", "payload": {"ref": "r", "finding": "accepted_exception"}}, headers=h).json()
    assert client.post(f"{base}/actions/{a['id']}/approve", headers=h).status_code == 403  # proposer cannot approve own change
    rh = auth(client.post(base + "/members", json={"name": "rev", "role": "reviewer"}, headers=h).json()["token"])
    ah = auth(client.post(base + "/members", json={"name": "ana", "role": "analyst"}, headers=h).json()["token"])
    assert client.post(f"{base}/actions/{a['id']}/approve", headers=ah).status_code == 403
    from flowmind import config
    monkeypatch.setattr(config.get_settings(), "approval_ttl_minutes", -1)
    assert client.post(f"{base}/actions/{a['id']}/approve", headers=rh).status_code == 200
    r = client.post(f"{base}/actions/{a['id']}/apply", headers=h)
    assert r.status_code == 409 and "expired" in r.json()["detail"]
    assert next(x for x in client.get(base + "/actions", headers=h).json() if x["id"] == a["id"])["status"] == "expired"


def test_modes(client, demo_ws):
    d = demo_ws
    h = d["h"]
    ask = {"run_id": d["run_id"], "record": {"type": "run"}, "intent": "save_scenario"}
    off = client.post(d["base"] + "/ask", json=ask, headers=h).json()
    assert off["proposal"] is None and "offline" in off["unavailable"]  # surfaced honestly
    assert client.post(d["base"] + "/ask/propose", json={"kind": "save_scenario", "payload": {"name": "n", "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}}, headers=h).status_code == 409
    client.patch(d["base"], json={"mode": "assisted"}, headers=h)
    on = client.post(d["base"] + "/ask", json=ask, headers=h).json()
    assert on["proposal"]["preview"]["after"] == {"kind": "reduce_rework_wait", "fraction": 0.5} and on["evidence"]
    assert client.get(d["base"] + "/actions", headers=h).json() == []  # a preview creates nothing
    p = client.post(d["base"] + "/ask/propose", json={"kind": on["proposal"]["kind"], "payload": on["proposal"]["payload"]}, headers=h).json()
    assert p["status"] == "proposed" and p["origin"] == "ask_panel"
    back = client.patch(d["base"], json={"mode": "offline"}, headers=h).json()
    assert back["pending_actions_invalidated"] == 1  # pending actions rechecked on mode switch
    client.patch(d["base"], json={"mode": "bounded"}, headers=h)
    auto = client.post(d["base"] + "/actions", json={"kind": "save_scenario", "payload": {"name": "auto", "policy": {"kind": "cap_rework_wait", "cap_hours": 12}}}, headers=h).json()
    assert auto["status"] == "applied" and auto["reversible"]
    manual = client.post(d["base"] + "/actions", json={"kind": "record_finding", "payload": {"ref": "r", "finding": "logging_gap"}}, headers=h).json()
    assert manual["status"] == "proposed"  # not allowlisted: still needs a person
    why = client.post(d["base"] + "/ask", json={"run_id": d["run_id"], "record": {"type": "run"}, "intent": "why_costly"}, headers=h).json()
    assert "20 of 100" in why["text"] and "960" in why["text"] and why["evidence"][0]["kind"] == "rework"


def test_projection_versus_observation_record(client, demo_ws):
    d = demo_ws
    fu = client.post(d["base"] + "/demo/followup", json={"extra_hours": 30}, headers=d["h"]).json()
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "followup_dataset_id": fu["dataset_id"], "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}, headers=d["h"]).json()
    f = client.get(f"{d['base']}/runs/{r['run_id']}", headers=d["h"]).json()["result"]["simulation"]["followup"]
    assert f["comparison"]["projected_extra_h_per_affected_case"]["value"] == pytest.approx(24.0)
    assert f["comparison"]["observed_extra_h_per_affected_case"]["value"] == pytest.approx(30.0)
    assert f["comparison"]["abs_pct_error"]["value"] == pytest.approx(0.2) and any("control group" in c for c in f["confounders"])
    recs = client.get(d["base"] + "/projections", headers=d["h"]).json()
    assert len(recs) == 1 and recs[0]["id"] == f["record_id"] and recs[0]["comparison"]["error_h"]["value"] == pytest.approx(6.0)


def test_theme_prefs_validation(client, demo_ws):
    h = demo_ws["h"]
    ok = {"version": 1, "preset": "orchid", "scheme": "dark", "contrast": "high", "density": "compact", "motion": "off", "typeScale": 1.1, "accent": "#3355AA"}
    assert client.put("/api/me/prefs", json=ok, headers=h).json() == ok and client.get("/api/me", headers=h).json()["prefs"] == ok
    for bad in [{**ok, "preset": "neon"}, {**ok, "accent": "red"}, {**ok, "typeScale": 9}, {**ok, "extra": 1}, {**ok, "accent": "#12345G"}]:
        assert client.put("/api/me/prefs", json=bad, headers=h).status_code == 422
    assert client.patch(demo_ws["base"], json={"default_theme": {**ok, "preset": "blueprint"}}, headers=h).json()["default_theme"]["preset"] == "blueprint"
    assert client.get("/api/me", headers=h).json()["prefs"]["preset"] == "orchid"  # personal choice kept over workspace default


def test_reset_and_missing_frontend(client, demo_ws):
    d = demo_ws
    client.post(d["base"] + "/demo/followup", json={}, headers=d["h"])
    new = client.post(d["base"] + "/demo/reset", headers=d["h"]).json()
    assert len(client.get(d["base"] + "/datasets", headers=d["h"]).json()) == 1 and len(client.get(d["base"] + "/runs", headers=d["h"]).json()) == 1
    assert client.get(f"{d['base']}/runs/{d['run_id']}", headers=d["h"]).status_code == 404 and new["run_id"] != d["run_id"]
    assert "has not been built" in client.get("/").text  # missing dependency: no built UI
    from flowmind.config import get_settings
    files = list((get_settings().data_dir / "originals" / d["workspace_id"]).glob("*"))
    assert len(files) == 1  # the follow-up original was deleted with the reset; only the reloaded sample remains


def test_missing_r4pm_is_reported_not_hidden(client, demo_ws, monkeypatch):
    from flowmind import engine
    monkeypatch.setattr(engine, "_r4pm_costs", lambda *a: None)
    d = demo_ws
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"]}, headers=d["h"]).json()
    c = client.get(f"{d['base']}/runs/{r['run_id']}", headers=d["h"]).json()["result"]["conformance"]
    assert c["cross_check"]["engine"] is None and "not installed" in c["cross_check"]["note"] and c["conforming_cases"]["value"] == 80


# ---------------------------------------------------------------- provider adapter (mocked transport; no live call)
def make_llm(handler, **kw):
    from flowmind.config import Settings
    from flowmind.llm import LLMClient
    s = Settings(llm_provider="huggingface", llm_model="org/model", llm_api_key="hf_testkey12345", llm_cooldown_s=60, **kw)
    return LLMClient(s, httpx.MockTransport(handler))


def test_provider_success_usage_and_unknown_price():
    seen = {}

    def ok(req):
        seen["url"], seen["auth"], seen["body"] = str(req.url), req.headers["authorization"], json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "20 of 100 cases loop."}}], "usage": {"prompt_tokens": 50, "completion_tokens": 9}})

    c = make_llm(ok)
    r = c.complete("s", "u")
    assert seen["url"] == "https://router.huggingface.co/v1/chat/completions" and seen["body"]["model"] == "org/model" and seen["auth"].startswith("Bearer ")
    assert (r.tokens_in, r.tokens_out, r.cost_usd, r.source) == (50, 9, None, "live")  # unknown price stays unknown
    priced = make_llm(ok, llm_price_in_per_mtok=1.0, llm_price_out_per_mtok=2.0).complete("s", "u")
    assert priced.cost_usd == pytest.approx((50 * 1 + 9 * 2) / 1e6)
    assert "hf_testkey" not in json.dumps(c.status())


def test_provider_failure_retries_cooldown_and_ceilings():
    from flowmind.llm import ProviderUnavailable
    n = {"calls": 0}

    def boom(req):
        n["calls"] += 1
        return httpx.Response(503)

    c = make_llm(boom)
    with pytest.raises(ProviderUnavailable, match="cooling down"):
        c.complete("s", "u")
    assert n["calls"] == 3  # 1 try + 2 bounded retries
    with pytest.raises(ProviderUnavailable, match="cooling down"):
        c.complete("s", "u")
    assert n["calls"] == 3 and c.status()["available"] is False
    capped = make_llm(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "x"}}], "usage": {"prompt_tokens": 9, "completion_tokens": 9}}), llm_token_ceiling=10)
    capped.complete("s", "u")
    with pytest.raises(ProviderUnavailable, match="token ceiling"):
        capped.complete("s", "u")

    def timeout(req):
        raise httpx.ReadTimeout("t")

    with pytest.raises(ProviderUnavailable):
        make_llm(timeout).complete("s", "u")


def test_assisted_run_uses_one_model_call_and_rejects_unsupported_numbers(client, demo_ws):
    from flowmind import llm
    d = demo_ws
    client.patch(d["base"], json={"mode": "assisted"}, headers=d["h"])
    calls = {"n": 0}

    def reply(text):
        def h(req):
            calls["n"] += 1
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 80, "completion_tokens": 20}})
        return h

    llm.set_client(make_llm(reply("20 cases repeat Approve, adding 960 case-hours; region mix may mislead.")))
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}, headers=d["h"]).json()
    p = client.get(f"{d['base']}/runs/{r['run_id']}", headers=d["h"]).json()["result"]["proposals"]
    assert calls["n"] == 1 and p["model_calls"] == 1 and p["interpretation"]["kind"] == "model_suggestion" and "960" in p["interpretation"]["text"]
    assert p["interpretation"]["cost_usd"] is None and p["interpretation"]["source"] == "live"
    llm.set_client(make_llm(reply("This will save 1,250,000 dollars.")))
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "seed": 2}, headers=d["h"]).json()
    p = client.get(f"{d['base']}/runs/{r['run_id']}", headers=d["h"]).json()["result"]["proposals"]
    assert p["interpretation"]["text"] is None and "not in the evidence" in p["interpretation"]["rejected"]
    llm.set_client(make_llm(lambda req: httpx.Response(500)))
    r = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "seed": 3}, headers=d["h"]).json()
    run = client.get(f"{d['base']}/runs/{r['run_id']}", headers=d["h"]).json()
    assert run["status"] == "succeeded" and run["result"]["proposals"]["interpretation"]["kind"] == "unavailable"  # provider failure does not fail the run
    llm.set_client(None)


def test_replay_mode_is_labelled(tmp_path):
    import hashlib

    from flowmind.config import Settings
    from flowmind.llm import LLMClient, ProviderUnavailable
    key = hashlib.sha256(("s" + "\x1f" + "u").encode()).hexdigest()[:16]
    (tmp_path / f"{key}.json").write_text(json.dumps({"text": "recorded answer", "model": "rec"}))
    c = LLMClient(Settings(llm_provider="replay", llm_replay_dir=tmp_path))
    r = c.complete("s", "u")
    assert r.source == "replay" and r.provider == "replay" and r.text == "recorded answer"
    with pytest.raises(ProviderUnavailable):
        c.complete("s", "other")
    with pytest.raises(ProviderUnavailable, match="offline"):
        LLMClient(Settings(llm_provider="offline")).complete("s", "u")


def test_correction_creates_revertible_version_and_originals_stay_untouched(client, demo_ws):
    import hashlib
    from pathlib import Path
    base, _ = fresh(client, demo_ws)
    h = demo_ws["h"]
    rh = auth(client.post(base + "/members", json={"name": "rev", "role": "reviewer"}, headers=h).json()["token"])
    head = "order_id,step,status,event_time,timezone,handled_by,region,priority\n"
    body = "".join(f"{c},{st},complete,2026-09-01T{t},UTC,u,N,s\n" for c, st, t in [("A", "Verify", "08:00:00"), ("A", "Approve", "08:00:00"), ("A", "Close", "10:00:00"), ("B", "Verify", "08:00:00"), ("B", "Close", "09:00:00")])
    s = upload(client, base, h, head + body).json()
    m = {**s["suggested_mapping"]["value"], "end_activities": ["Close"]}
    ds = client.post(base + "/datasets", json={"source_id": s["id"], "mapping": m}, headers=h).json()
    assert ds["versions"][0]["stats"]["cases_quarantined"] == 1
    from flowmind.db import session_scope
    from flowmind.models import SourceFile
    with session_scope() as db:
        path = Path(db.get(SourceFile, s["id"]).stored_path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.read_text() == head + body  # original stored byte for byte
    issues = client.get(f"{base}/datasets/{ds['id']}/issues", headers=h).json()
    tied = [i for i in issues if i["reason"] == "ambiguous_tie"]
    assert len(tied) == 2 and all(i["case"].startswith("C-") for i in tied)  # aliases only
    corr = {"kind": "tie_order", "case_alias": tied[0]["case"], "event_ids": [i["event_id"] for i in tied]}
    a = client.post(base + "/actions", json={"kind": "apply_correction", "payload": {"dataset_id": ds["id"], "correction": corr}}, headers=h).json()
    assert a["diff"]["before"]["cases_quarantined"] == 1 and a["diff"]["after"]["cases_quarantined"] == 0  # preview of the diff, nothing applied
    assert client.get(base + "/datasets", headers=h).json()[0]["versions"][0]["active"]
    client.post(f"{base}/actions/{a['id']}/approve", headers=rh)
    assert client.post(f"{base}/actions/{a['id']}/apply", headers=h).json()["status"] == "applied"
    vs = client.get(base + "/datasets", headers=h).json()[0]["versions"]
    assert [v["active"] for v in vs] == [False, True] and vs[1]["stats"]["cases_quarantined"] == 0 and vs[0]["valid_to"] and vs[1]["content_hash"] != vs[0]["content_hash"]
    assert client.post(f"{base}/actions/{a['id']}/undo", headers=rh).json()["status"] == "undone"
    vs = client.get(base + "/datasets", headers=h).json()[0]["versions"]
    assert [v["active"] for v in vs] == [True, False]  # reprocessing reversed
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha


def test_log_redaction():
    from flowmind.security import redact
    out = redact("failed with Bearer abcdefghijklmnop and hf_ABCDEFGH1234 and fm_abcdefgh-ijkl")
    assert "abcdefghijklmnop" not in out and "hf_ABCDEFGH1234" not in out and "fm_abcdefgh" not in out and out.count("[redacted]") == 3
