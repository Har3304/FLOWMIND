"""Security hardening and the adaptive investigation layer. Model planner tests use a scripted mock transport."""
import csv
import io
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from conftest import auth

from flowmind import agent, demo, ingest


# ---------------------------------------------------------------- security
def test_expired_and_revoked_tokens(client, demo_ws):
    from flowmind.db import session_scope
    from flowmind.models import User
    h = demo_ws["h"]
    me = client.get("/api/me", headers=h).json()
    assert me["user"]["token_expires_at"]
    rot = client.post("/api/auth/rotate", headers=h).json()
    assert client.get("/api/me", headers=h).status_code == 401  # the old token dies at once
    h2 = auth(rot["token"])
    assert client.get("/api/me", headers=h2).status_code == 200
    with session_scope() as db:
        db.get(User, me["user"]["id"]).token_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    r = client.get(demo_ws["base"] + "/runs", headers=h2)
    assert r.status_code == 401 and "expired" in r.json()["detail"]
    with session_scope() as db:
        db.get(User, me["user"]["id"]).token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    assert client.post("/api/auth/revoke", headers=h2).json() == {"revoked": True}
    assert client.get("/api/me", headers=h2).status_code == 401


def test_member_removal_revokes_access(client, demo_ws):
    d = demo_ws
    m = client.post(d["base"] + "/members", json={"name": "temp", "role": "analyst"}, headers=d["h"]).json()
    mh = auth(m["token"])
    assert client.get(d["base"] + "/runs", headers=mh).status_code == 200
    assert client.delete(f"{d['base']}/members/{m['user_id']}", headers=mh).status_code == 403  # analysts cannot manage people
    assert client.delete(f"{d['base']}/members/{m['user_id']}", headers=d["h"]).json() == {"removed": True}
    assert client.get(d["base"] + "/runs", headers=mh).status_code == 401
    assert any(x["revoked"] for x in client.get(d["base"] + "/members", headers=d["h"]).json()) is False  # removed members are gone from the list


def test_auth_rate_limit_and_demo_rate_limit(client):
    good = auth(client.post("/api/demo/session").json()["token"])
    codes = [client.get("/api/me", headers=auth(f"fm_wrong{i}")).status_code for i in range(13)]
    assert codes[:10] == [401] * 10 and codes[10:] == [429] * 3
    assert client.get("/api/me", headers=good).status_code == 200  # audit finding F-04: a valid token is not locked out by others' failures
    from flowmind.security import LIMITS
    LIMITS.reset()
    made = [client.post("/api/demo/session").status_code for _ in range(8)]
    assert made[:6] == [200] * 6 and made[6:] == [429] * 2


def test_demo_resource_ceilings(client, demo_ws, monkeypatch):
    from flowmind import config
    d = demo_ws
    monkeypatch.setattr(config.get_settings(), "demo_max_datasets", 2)
    monkeypatch.setattr(config.get_settings(), "demo_max_runs", 2)
    monkeypatch.setattr(config.get_settings(), "demo_max_upload_bytes", 100)
    assert client.post(d["base"] + "/demo/followup", json={}, headers=d["h"]).status_code == 200
    assert client.post(d["base"] + "/demo/followup", json={}, headers=d["h"]).status_code == 429
    assert client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"]}, headers=d["h"]).status_code == 200
    assert client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"]}, headers=d["h"]).status_code == 429
    assert client.post(d["base"] + "/investigations", json={"dataset_id": d["dataset_id"], "objective": "why slow"}, headers=d["h"]).status_code == 429
    big = client.post(d["base"] + "/sources", files={"file": ("a.csv", io.BytesIO(b"a,b\n" + b"1,2\n" * 100), "text/csv")}, headers=d["h"])
    assert big.status_code == 413


def test_audit_log_records_changes_exports_and_refusals(client, demo_ws):
    d = demo_ws
    other = client.post("/api/demo/session").json()
    client.get(f"{d['base']}/runs/{d['run_id']}", headers=auth(other["token"]))          # cross-workspace attempt -> 404
    client.get(f"{d['base']}/runs/{d['run_id']}/export?format=html", headers=d["h"])     # export
    client.patch(d["base"], json={"mode": "assisted"}, headers=d["h"])                   # change
    vh = auth(client.post(d["base"] + "/members", json={"name": "v", "role": "viewer"}, headers=d["h"]).json()["token"])
    assert client.get(d["base"] + "/audit", headers=vh).status_code == 403               # audit is admin-only
    log = client.get(d["base"] + "/audit", headers=d["h"]).json()
    seen = {(x["method"], x["route"].split("/api/ws/:id")[-1], x["status"]) for x in log}
    assert ("GET", "/runs/:id", 404) in seen and ("GET", "/runs/:id/export", 200) in seen and ("PATCH", "", 200) in seen and ("GET", "/audit", 403) in seen
    assert all(":id" in x["route"] or "ws" not in x["route"] for x in log) and "fm_" not in json.dumps(log)
    intruder = next(x for x in log if x["status"] == 404)
    assert intruder["user_id"] and intruder["user_id"] != client.get("/api/me", headers=d["h"]).json()["user"]["id"]


# ---------------------------------------------------------------- adaptive investigation
def log(**kw):
    rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(**kw))))
    return rows


def run_rules(rows, objective, spec=demo.DEMO_MODEL):
    p = ingest.process_rows(rows, demo.DEMO_MAPPING, [], "s")
    inv = agent.Investigation(p.events, ["Close"], spec, ["reduce_rework_wait", "cap_rework_wait"], objective, stats=p.stats)
    return agent.investigate(inv, agent.RulePlanner())


def tools(st):
    return [s["tool"] + (":" + s["args"]["kind"] if s["tool"] == "test_hypothesis" else "") for s in st["steps"]]


def test_planner_adapts_to_objective_and_to_what_it_finds():
    loop = run_rules(log(), "Why are some orders so slow?")
    assert loop["intent"] == "delay" and loop["recommendation"]["decision"] == "trial_change"
    assert {h["id"]: h["status"] for h in loop["hypotheses"]} == {"H-loop_wait": "supported", "H-cohort": "refuted", "H-period": "refuted"}
    assert sorted(round(s["modeled_reduction_case_hours"]["value"]) for s in loop["simulations"]) == [240, 480, 480]
    assert all(c["passed"] for c in loop["validation"]) and len(loop["validation"]) >= 9
    # same question, different evidence: no loop -> it must not test the loop or simulate, and tests other explanations instead
    noloop = run_rules(log(n_rework=0), "Why are some orders so slow?")
    assert "test_hypothesis:loop_wait" not in tools(noloop) and "simulate" not in tools(noloop)
    assert "test_hypothesis:slow_step" in tools(noloop) and noloop["recommendation"]["decision"] != "trial_change" and noloop["simulations"] == []
    # different question, same evidence: a compliance objective goes to conformance and does not simulate
    comp = run_rules(log(), "Are we following the mandatory approval process?")
    assert comp["intent"] == "compliance" and "check_conformance" in tools(comp) and "simulate" not in tools(comp)
    assert comp["recommendation"]["decision"] == "review_deviations"
    assert tools(loop) != tools(noloop) != tools(comp)


def test_uncertain_evidence_produces_requests_not_recommendations():
    rows = log(n_orders=30, n_rework=2, incomplete=12)   # few affected cases, many open cases
    st = run_rules(rows, "Why are orders slow?")
    assert any("excluded" in e for e in st["evidence_requests"])
    h = {x["kind"]: x["status"] for x in st["hypotheses"]}
    assert h["loop_wait"] == "inconclusive" and st["simulations"] == [] and st["recommendation"]["decision"] != "trial_change"
    assert any("inconclusive" in e for e in st["evidence_requests"])


def test_planted_cohort_effect_is_found_as_a_competing_explanation():
    rows = log(seed=3)
    from datetime import datetime as dt
    for r in rows:  # plant: West region cases take 40 h longer at fulfilment, loop or not
        if r["region"] == "West" and r["step"] in ("Fulfill", "Close"):
            r["event_time"] = (dt.fromisoformat(r["event_time"]) + timedelta(hours=40)).strftime("%Y-%m-%dT%H:%M:%S")
    st = run_rules(rows, "Why are some orders slow?")
    co = next(h for h in st["hypotheses"] if h["kind"] == "cohort")
    assert co["status"] == "supported" and "region" in co["explanation"] and "West" in co["explanation"]
    assert st["recommendation"].get("caution") or st["recommendation"]["decision"] == "investigate_other_cause"
    assert st["recommendation"]["strength"] != "strong"


def scripted(replies):
    it = iter(replies)
    calls = []

    def h(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": next(it)}}], "usage": {"prompt_tokens": 400, "completion_tokens": 60}})
    return h, calls


def model_inv(handler, objective="Why are some orders slow?", max_calls=5):
    from flowmind.config import Settings
    from flowmind.llm import LLMClient
    p = ingest.process_rows(log(), demo.DEMO_MAPPING, [], "s")
    inv = agent.Investigation(p.events, ["Close"], demo.DEMO_MODEL, ["reduce_rework_wait", "cap_rework_wait"], objective, stats=p.stats)
    c = LLMClient(Settings(llm_provider="huggingface", llm_model="org/m", llm_api_key="hf_x12345678"), httpx.MockTransport(handler))
    return agent.investigate(inv, agent.ModelPlanner(c, max_calls))


def test_model_planner_chooses_tools_and_numbers_stay_deterministic():
    replies = [
        json.dumps({"actions": [{"tool": "profile_data", "args": {}, "why": "trust first"}, {"tool": "rank_bottlenecks", "args": {}, "why": "find the wait"}]}),
        'Sure. {"actions": [{"tool": "test_hypothesis", "args": {"kind": "loop_wait"}, "why": "loop tops the list"}, {"tool": "test_hypothesis", "args": {"kind": "cohort", "attribute": "region"}, "why": "rival"}]}',
        json.dumps({"actions": [{"tool": "simulate", "args": {"policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}, "why": "supported"}, {"tool": "validate_numbers", "args": {}, "why": "check"}]}),
        json.dumps({"finish": True, "summary": "20 of 100 cases repeat Approve; halving the loop wait models 480 case-hours."}),
    ]
    h, calls = scripted(replies)
    st = model_inv(h)
    assert [s["tool"] for s in st["steps"]] == ["profile_data", "rank_bottlenecks", "test_hypothesis", "test_hypothesis", "simulate", "validate_numbers"]
    assert all(s["chosen_by"] == "model" for s in st["steps"]) and st["planner"] == "model"
    assert st["usage"]["model_calls"] == 4 and st["usage"]["tokens_in"] == 1600 and st["usage"]["cost_known"] is False  # 4 calls for 6 tool steps; price unknown
    assert st["simulations"][0]["modeled_reduction_case_hours"]["value"] == pytest.approx(480.0)
    assert st["summary"]["kind"] == "model_suggestion" and "480" in st["summary"]["text"]
    assert "rank_bottlenecks" in calls[1]["messages"][1]["content"]  # later calls see earlier results
    assert "ORD-" not in json.dumps(calls) and "approver" not in json.dumps(calls)  # no raw identifiers leave the server


def test_model_planner_is_fenced():
    replies = [
        json.dumps({"actions": [{"tool": "delete_everything", "args": {}}, {"tool": "simulate", "args": {"policy": {"kind": "skip_activity", "activity": "Approve"}}, "why": "faster"},
                                {"tool": "test_hypothesis", "args": {"kind": "astrology"}}]}),
        "I think we are done!",                                                               # not JSON
        json.dumps({"finish": True, "summary": "This saves 1,000,000 dollars."}),            # tries to finish unvalidated with an invented number
        json.dumps({"finish": True, "summary": "This saves 1,000,000 dollars."}),
    ]
    h, _ = scripted(replies + [json.dumps({"finish": True})] * 4)
    st = model_inv(h, max_calls=4)
    assert st["usage"]["invalid_model_actions"] >= 3
    refused = [s for s in st["steps"] if s["result"].startswith("refused")]
    assert any("approved list" in s["result"] for s in refused)                 # the mandatory step cannot be simulated away
    assert not any(s["tool"] == "delete_everything" for s in st["steps"])
    assert st["validation"] and all(c["passed"] for c in st["validation"])      # validation is enforced by the executor
    assert st["summary"]["kind"] == "calculated" and "1,000,000" not in st["summary"]["text"] and "not in the evidence" in st["summary_rejected"]
    assert st["usage"]["model_calls"] <= 4                                       # budget respected
    assert any(s["chosen_by"] == "rules" for s in st["steps"])                   # rule planner took over when the model was useless


def test_provider_outage_falls_back_to_rules():
    st = model_inv(lambda req: httpx.Response(503))
    assert st["usage"]["model_calls"] == 0 and st["recommendation"]["decision"] == "trial_change" and all("rule planner" in s["why"] for s in st["steps"][:3])


def test_investigation_api_offline_and_permissions(client, demo_ws):
    d = demo_ws
    r = client.post(d["base"] + "/investigations", json={"dataset_id": d["dataset_id"], "objective": "Why do some orders take so long?"}, headers=d["h"]).json()
    assert r["planner"] == "rules" and r["status"] == "succeeded"   # offline mode: no model, even on "auto"
    i = client.get(f"{d['base']}/investigations/{r['id']}", headers=d["h"]).json()
    st = i["state"]
    assert st["recommendation"]["decision"] == "trial_change" and st["usage"]["model_calls"] == 0 and len(st["steps"]) >= 10
    assert "ORD-" not in json.dumps(st)
    assert client.post(d["base"] + "/investigations", json={"dataset_id": d["dataset_id"], "objective": "why slow", "planner": "model"}, headers=d["h"]).status_code == 409
    other = auth(client.post("/api/demo/session").json()["token"])
    assert client.get(f"{d['base']}/investigations/{r['id']}", headers=other).status_code == 404
    vh = auth(client.post(d["base"] + "/members", json={"name": "v", "role": "viewer"}, headers=d["h"]).json()["token"])
    assert client.post(d["base"] + "/investigations", json={"dataset_id": d["dataset_id"], "objective": "why slow"}, headers=vh).status_code == 403
    assert client.get(d["base"] + "/investigations", headers=vh).json()[0]["decision"] == "trial_change"


def test_run_result_carries_discovered_model_boxplot_and_modelled_edges(client, demo_ws):
    d = demo_ws
    res = client.get(f"{d['base']}/runs/{d['run_id']}", headers=d["h"]).json()
    a, s = res["result"]["analysis"], res["result"]["simulation"]
    assert a["discovered_model"]["available"] and a["discovered_model"]["operators"].get("loop") == 1 and a["discovered_model"]["fitness"]["value"] == pytest.approx(1.0)
    (eid, e), = s["modeled_edges"].items()
    obs = next(x for x in a["edges"] if x["id"] == eid)
    assert obs["total_wait_h"]["value"] - e["total_wait_h"]["value"] == pytest.approx(480.0) and e["mean_wait_h"]["kind"] == "estimated"
    b = s["boxplot"]
    assert b["observed"]["n"] == 20 and b["observed"]["median"] - b["modeled"]["median"] == pytest.approx(24.0)
    assert res["summary"]["modeled_reduction_case_hours"]["value"] == pytest.approx(480.0)
    # a discovered tree can be proposed, approved and then used for conformance: the loop becomes a valid path
    act = client.post(d["base"] + "/actions", json={"kind": "set_reviewed_model", "payload": {"spec": {"tree": a["discovered_model"]["tree"], "end_activities": ["Close"]}}}, headers=d["h"]).json()
    client.post(f"{d['base']}/actions/{act['id']}/approve", headers=d["h"])
    assert client.post(f"{d['base']}/actions/{act['id']}/apply", headers=d["h"]).json()["status"] == "applied"
    hist = client.get(d["base"] + "/model", headers=d["h"]).json()
    assert [h["version_no"] for h in hist["history"]] == [2, 1] and hist["model"]["kind"] == "tree" and "↺" in hist["model"]["notation"]
    r2 = client.post(d["base"] + "/runs", json={"dataset_id": d["dataset_id"], "policy": {"kind": "reduce_rework_wait", "fraction": 0.5}}, headers=d["h"]).json()
    c = client.get(f"{d['base']}/runs/{r2['run_id']}", headers=d["h"]).json()["result"]["conformance"]
    assert c["model_kind"] == "tree" and c["conforming_cases"]["value"] == 100 and c["valid_alternative_paths"] == 2 and c["precision"]["value"] > 0.5


def test_every_workspace_route_refuses_another_tenant(client, demo_ws):
    """Exhaustive sweep: every route under /api/ws/{ws_id}, every method, with another tenant's valid token."""
    from flowmind.api import app
    d = demo_ws
    intruder = auth(client.post("/api/demo/session").json()["token"])
    fill = {"ws_id": d["workspace_id"], "run_id": d["run_id"], "ds_id": d["dataset_id"], "source_id": "0" * 32, "action_id": "0" * 32, "inv_id": "0" * 32, "user_id": "0" * 32, "alias": "C-000000", "verb": "approve"}
    seen = 0
    for r in app.routes:
        path = getattr(r, "path", "")
        if not path.startswith("/api/ws/{ws_id}"):
            continue
        url = path
        for k, v in fill.items():
            url = url.replace("{" + k + "}", v)
        assert "{" not in url, path
        for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
            resp = client.request(m, url, headers=intruder, json={} if m in ("POST", "PUT", "PATCH") else None)
            assert resp.status_code == 404, (m, path, resp.status_code)
            assert client.request(m, url, json={} if m in ("POST", "PUT", "PATCH") else None).status_code == 401, (m, path)
            seen += 1
    assert seen >= 35


def test_demo_visitor_cannot_escape_demo_ceilings(client, demo_ws, monkeypatch):
    """Audit finding F-03: extra workspaces created by a demo visitor are capped and keep the demo limits."""
    from flowmind import config
    h = demo_ws["h"]
    w = client.post("/api/workspaces", json={"name": "one"}, headers=h)
    assert w.status_code == 200 and w.json()["expires_at"]
    assert client.post("/api/workspaces", json={"name": "two"}, headers=h).status_code == 429
    monkeypatch.setattr(config.get_settings(), "demo_max_upload_bytes", 100)
    big = client.post(f"/api/ws/{w.json()['id']}/sources", files={"file": ("a.csv", io.BytesIO(b"a,b\n" + b"1,2\n" * 100), "text/csv")}, headers=h)
    assert big.status_code == 413


def test_unrecognised_objective_is_flagged_offline():
    st = run_rules(log(), "Quelle est la couleur du ciel ?")
    assert st["intent"] == "general" and "did not recognise" in st["objective_note"]
    assert "objective_note" not in run_rules(log(), "Why are orders slow?")


def test_choice_violation_is_not_called_a_repeat():
    """Audit finding F-05: taking both branches of a choice is 'not allowed on this path', not a repeat."""
    import pytest
    pytest.importorskip("r4pm")
    from test_acceptance import TREE, _ev

    from flowmind import engine
    c = engine.conformance(_ev([("R", "V", "A", "F", "P", "Q", "Close")]), {"tree": TREE, "end_activities": ["Close"]})
    kinds = {(d["type"], d["activity"]) for d in c["variants"][0]["deviations"]}
    assert kinds == {("step_not_allowed_on_this_path", "F")} or kinds == {("step_not_allowed_on_this_path", "P"), ("step_not_allowed_on_this_path", "Q")}
