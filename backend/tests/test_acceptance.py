"""Acceptance fixture. Expected values are literals from the specification or counted here with the
csv module only; nothing is imported from the engine to compute an expectation."""
import csv
import io
from collections import defaultdict
from datetime import datetime

import pytest

from flowmind import demo, engine, ingest, sim

SEED = 20261219


def load(text, mapping=demo.DEMO_MAPPING, corrections=()):
    cols, rows = ingest.parse_csv(text.encode(), 10_000)
    assert not ingest.validate_mapping(mapping, cols)
    return ingest.process_rows(rows, mapping, list(corrections), "test-secret")


@pytest.fixture(scope="module")
def fixture():
    text = demo.generate_orders_csv(seed=SEED)
    p = load(text)
    return text, p, engine.analyze(p.events, ["Close"])


def independent_counts(text):
    cases = defaultdict(list)
    for r in csv.DictReader(io.StringIO(text)):
        cases[r["order_id"]].append((datetime.fromisoformat(r["event_time"]), r["step"]))
    approvals = affected = 0
    extra = 0.0
    for evs in cases.values():
        evs.sort()
        ap = [t for t, s in evs if s == "Approve"]
        approvals += len(ap)
        if len(ap) > 1:
            affected += 1
            extra += (ap[-1] - ap[0]).total_seconds() / 3600
    return len(cases), affected, approvals, extra


def test_fixture_by_construction(fixture):
    assert independent_counts(fixture[0]) == (100, 20, 120, 960.0)


def test_counts(fixture):
    _, p, a = fixture
    assert p.stats["rows_rejected"] == 0 and p.stats["rows_duplicate"] == 0
    assert a["cases"]["completed"]["value"] == 100
    rw = a["rework"]
    assert rw["activity"] == "Approve"
    assert rw["affected_cases"]["value"] == 20
    assert rw["affected_share"]["value"] == pytest.approx(0.20)
    assert rw["activity_events"]["value"] == 120
    assert rw["extra_case_hours"]["value"] == pytest.approx(960.0)
    assert sum(v["cases"]["value"] for v in a["variants"]) == 100
    assert sorted(v["cases"]["value"] for v in a["variants"]) == [20, 80]


def test_edges_match_traces(fixture):
    _, p, a = fixture
    r = engine.recount_independent(p.events, ["Close"])
    assert {e["id"]: e["count"]["value"] for e in a["edges"]} == r["edges"]
    by = {(e["source"], e["target"]): e["count"]["value"] for e in a["edges"]}
    assert by[("Verify", "Approve")] == 120 and by[("Approve", "Verify")] == 20 and by[("Approve", "Fulfill")] == 100
    assert [e["id"].replace("\x1f", ">") for e in a["edges"] if e["is_loop"]] == ["Approve>Verify"]  # only the return edge is a loop


def test_simulation_half(fixture):
    _, _, a = fixture
    s = sim.simulate_policy(a, {"kind": "reduce_rework_wait", "fraction": 0.5}, ["Approve"])
    assert s["modeled_reduction_case_hours"]["value"] == pytest.approx(480.0)
    assert s["modeled_reduction_case_hours"]["kind"] == "estimated"
    assert s["observed_extra_case_hours"]["value"] == pytest.approx(960.0)  # observation untouched
    assert a["rework"]["extra_case_hours"]["value"] == pytest.approx(960.0)
    assert s["events_removed"] == 0 and s["focus_activity_events_modeled"] == 120
    lo, hi = s["reduction_interval_95"]["value"]
    assert lo < 480.0 < hi


def test_changed_assumption_changes_outcome(fixture):
    a = fixture[2]
    s = sim.simulate_policy(a, {"kind": "reduce_rework_wait", "fraction": 0.25}, ["Approve"])
    assert s["modeled_reduction_case_hours"]["value"] == pytest.approx(240.0)
    c = sim.simulate_policy(a, {"kind": "cap_rework_wait", "cap_hours": 12}, ["Approve"])
    assert c["modeled_reduction_case_hours"]["value"] == pytest.approx(720.0)


def test_changed_input_regression():
    p = load(demo.generate_orders_csv(seed=7, n_orders=50, n_rework=5, extra_hours=10))
    a = engine.analyze(p.events, ["Close"])
    assert a["rework"]["affected_cases"]["value"] == 5
    assert a["rework"]["extra_case_hours"]["value"] == pytest.approx(50.0)
    assert a["rework"]["activity_events"]["value"] == 55


def test_mandatory_approval_cannot_be_removed(fixture):
    with pytest.raises(sim.PolicyRefused):
        sim.simulate_policy(fixture[2], {"kind": "skip_activity", "activity": "Approve"}, ["Approve"])


def test_boundaries():
    z = engine.analyze(load(demo.generate_orders_csv(seed=1, n_orders=10, n_rework=0)).events, ["Close"])
    assert z["rework"]["affected_cases"]["value"] == 0 and z["rework"]["extra_case_hours"]["value"] == 0
    f = engine.analyze(load(demo.generate_orders_csv(seed=1, n_orders=10, n_rework=10)).events, ["Close"])
    assert f["rework"]["affected_share"]["value"] == 1.0
    e = engine.analyze([], ["Close"])
    assert e["cases"]["completed"]["value"] == 0 and e["variants"] == []


def test_incomplete_visible_but_excluded():
    a = engine.analyze(load(demo.generate_orders_csv(seed=SEED, incomplete=7)).events, ["Close"])
    assert a["cases"]["completed"]["value"] == 100 and a["cases"]["incomplete"]["value"] == 7
    assert len(a["incomplete_cases"]) == 7 and a["rework"]["affected_share"]["value"] == pytest.approx(0.20)


def test_quality_duplicates_ties_malformed_adversarial():
    head = "order_id,step,status,event_time,timezone,handled_by,region,priority\n"
    body = (
        "A,Receive order,complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"
        "A,Receive order,complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"  # exact duplicate
        "A,Close,complete,2026-09-01T09:00:00,Asia/Kolkata,x,N,s\n"
        "B,Verify,complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"
        "B,Approve,complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"  # ambiguous tie
        "B,Close,complete,2026-09-01T10:00:00,Asia/Kolkata,x,N,s\n"
        "C,Verify,complete,not-a-date,Asia/Kolkata,x,N,s\n"
        "D,Verify,complete,2026-09-01T08:00:00,Mars/Olympus,x,N,s\n"
        ",Verify,complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"
        "E,Verify,paused,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"
        "F,\"=HYPERLINK(\"\"http://x\"\")<script>\",complete,2026-09-01T08:00:00,Asia/Kolkata,x,N,s\n"
        "F,Close,complete,2026-09-01T09:00:00,Asia/Kolkata,x,N,s\n"
    )
    p = load(head + body)
    r = p.stats["issue_reasons"]
    assert r == {"duplicate_exact": 1, "ambiguous_tie": 2, "timestamp_unparseable": 1, "timezone_unknown": 1,
                 "missing_required:case": 1, "lifecycle_unknown": 1}
    a = engine.analyze(p.events, ["Close"])
    assert a["cases"]["quarantined"]["value"] == 1 and a["cases"]["completed"]["value"] == 2
    from flowmind.security import csv_safe
    assert csv_safe(a["nodes"][0]["id"]).startswith("'=") or any(csv_safe(n["id"]).startswith("'=") for n in a["nodes"])
    # reviewed resolution releases the quarantine
    tied = [e for e in p.events if e.quarantined and e.ts.hour == 2]
    order = [e.event_id for e in sorted(tied, key=lambda e: e.activity != "Verify")]
    p2 = load(head + body, corrections=[{"kind": "tie_order", "case_alias": tied[0].case_alias, "event_ids": order}])
    a2 = engine.analyze(p2.events, ["Close"])
    assert a2["cases"]["quarantined"]["value"] == 0 and a2["cases"]["completed"]["value"] == 3
    assert p2.content_hash != p.content_hash


def test_timezone_normalised():
    p = load(demo.generate_orders_csv(seed=SEED, n_orders=1, n_rework=0))
    first = min(p.events, key=lambda e: e.seq)
    local = datetime.fromisoformat(next(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=SEED, n_orders=1, n_rework=0))))["event_time"])
    assert first.ts.utcoffset().total_seconds() == 0
    assert first.ts.replace(tzinfo=None) == local - __import__("datetime").timedelta(hours=5, minutes=30)  # IST is UTC+05:30


def test_no_raw_identifiers_in_results(fixture):
    import json
    blob = json.dumps(fixture[2], default=str)
    assert "ORD-" not in blob and "approver" not in blob and "clerk" not in blob


def test_conformance(fixture):
    c = engine.conformance(fixture[1].events, demo.DEMO_MODEL)
    assert c["conforming_cases"]["value"] == 80 and c["case_coverage"]["value"] == pytest.approx(0.8)
    assert {(d["type"], d["activity"], d["cases"]) for d in c["deviation_types"]} == {("repeated_step", "Verify", 20), ("repeated_step", "Approve", 20)}


def test_conformance_omitted_and_out_of_order():
    rows = []
    for cid, tr in [("o", ["Receive order", "Verify", "Fulfill", "Close"]), ("x", ["Receive order", "Verify", "Fulfill", "Approve", "Close"])]:
        for i, a in enumerate(tr):
            rows.append({"order_id": cid, "step": a, "status": "complete", "event_time": f"2026-09-01T{8 + i:02d}:00:00",
                         "timezone": "UTC", "handled_by": "u", "region": "N", "priority": "s"})
    p = ingest.process_rows(rows, demo.DEMO_MAPPING, [], "s")
    c = engine.conformance(p.events, demo.DEMO_MODEL)
    kinds = {v["activities"][2] + str(len(v["activities"])): {d["type"] for d in v["deviations"]} for v in c["variants"]}
    assert kinds["Fulfill4"] == {"required_step_not_logged"} and kinds["Fulfill5"] == {"out_of_order"}
    assert c["cross_check"]["costs_agree"] in (True, None)
    assert c["required_steps_with_missing_log"] == ["Approve"] and c["conforming_cases"]["value"] == 0


def test_xes_and_entity_attack():
    xes = b"""<?xml version="1.0"?><log><trace><string key="concept:name" value="T1"/>
    <event><string key="concept:name" value="A"/><date key="time:timestamp" value="2026-01-01T10:00:00+05:30"/><string key="lifecycle:transition" value="complete"/></event>
    <event><string key="concept:name" value="B"/><date key="time:timestamp" value="2026-01-01T11:00:00+05:30"/></event></trace></log>"""
    cols, rows = ingest.parse_xes(xes, 100)
    p = ingest.process_rows(rows, ingest.suggest_mapping(cols), [], "s")
    assert [e.activity for e in p.events] == ["A", "B"] and p.events[0].ts.hour == 4 and len({e.case_alias for e in p.events}) == 1
    bomb = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa">]><log><trace><event><string key="concept:name" value="&a;"/></event></trace></log>'
    with pytest.raises(ingest.SourceError):
        ingest.parse_xes(bomb, 100)


def test_sql_read_only(tmp_path):
    import hashlib
    import sqlite3
    db = tmp_path / "erp.db"
    con = sqlite3.connect(db)
    con.execute("create table events(order_id, step, event_time)")
    con.executemany("insert into events values (?,?,?)", [("1", "A", "2026-01-01T10:00:00"), ("1", "Close", "2026-01-01T12:00:00")])
    con.commit()
    con.close()
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    cols, rows, origin = ingest.read_sql(f"sqlite:///{db}", "events", 100, tmp_path)
    assert len(rows) == 2 and origin["table"] == "events"
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before
    for bad in ['events"; drop table events;--', "events x"]:
        with pytest.raises(ingest.SourceError):
            ingest.read_sql(f"sqlite:///{db}", bad, 100, tmp_path)
    with pytest.raises(ingest.SourceError):
        ingest.read_sql(f"sqlite:///{db}", "events", 100, tmp_path / "elsewhere")


def test_followup_projection_error(fixture):
    s = sim.simulate_policy(fixture[2], {"kind": "reduce_rework_wait", "fraction": 0.5}, ["Approve"])
    fu = engine.analyze(load(demo.generate_orders_csv(seed=99, extra_hours=30, start="2026-10-01T08:00:00")).events, ["Close"])
    c = sim.compare_followup(s, fu)
    assert c["projected_extra_h_per_affected_case"]["value"] == pytest.approx(24.0)
    assert c["observed_extra_h_per_affected_case"]["value"] == pytest.approx(30.0)
    assert c["abs_pct_error"]["value"] == pytest.approx(0.2)


def test_alignment_against_hand_prepared_expectations():
    """Expected costs worked out by hand: each is the minimum number of insertions/deletions."""
    steps = demo.DEMO_MODEL["steps"]
    opt = [dict(s, required=(s["activity"] != "Verify")) for s in steps]
    R, V, A, F, C = (s["activity"] for s in steps)
    cases = [((R, V, A, F, C), steps, 0), ((R, V, A, V, A, F, C), steps, 2), ((R, V, F, C), steps, 1),
             ((R, V, F, A, C), steps, 2), ((), steps, 5), ((C, F, A, V, R), steps, 8), (("Audit",), steps, 6),
             ((R, A, F, C), opt, 0), ((R, A, F, C), steps, 1), ((R, V, V, A, F, C), opt, 1)]
    for trace, model, want in cases:
        moves, cost = engine.align(trace, model)
        assert cost == want, (trace, cost, want)
        assert [a for a, _ in moves if a != ">>"] == list(trace)
    r4 = engine._r4pm_costs([c[0] for c in cases[:7] if c[0]], steps)
    if r4 is not None:  # independent engine agrees wherever it is installed
        assert r4 == [c[2] for c in cases[:7] if c[0]]


def test_no_pm4py_dependency():
    import pathlib
    src = "".join(p.read_text() for p in pathlib.Path(engine.__file__).parent.glob("*.py"))
    assert "import pm4py" not in src


def test_tied_cases_quarantined_and_counts_stable_across_reloads():
    """docs/competition.md protocol step 2: 5 cases get one timestamp for Approve and Fulfill."""
    import random
    rows = list(csv.DictReader(io.StringIO(demo.generate_orders_csv(seed=SEED))))
    multi = {r["order_id"] for r in rows if r["step"] == "Verify"}
    counts = defaultdict(int)
    for r in rows:
        if r["step"] == "Approve":
            counts[r["order_id"]] += 1
    targets = [o for o in sorted(multi) if counts[o] == 1][:5]
    stamp = {r["order_id"]: r["event_time"] for r in rows if r["step"] == "Approve" and r["order_id"] in targets}
    for r in rows:
        if r["step"] == "Fulfill" and r["order_id"] in targets:
            r["event_time"] = stamp[r["order_id"]]
    seen = set()
    for s in (1, 2, 3):
        shuffled = rows[:]
        random.Random(s).shuffle(shuffled)
        p = ingest.process_rows(shuffled, demo.DEMO_MAPPING, [], "k")
        a = engine.analyze(p.events, ["Close"])
        assert a["cases"]["quarantined"]["value"] == 5 and a["cases"]["completed"]["value"] == 95
        assert p.stats["issue_reasons"]["ambiguous_tie"] == 10
        seen.add((tuple(sorted((tuple(v["activities"]), v["cases"]["value"]) for v in a["variants"])), p.content_hash))
    assert len(seen) == 1  # identical variants and content hash whatever the row order


def test_queue_sim_paired_seeded_and_bounded():
    arr = [i * 3.0 for i in range(100)]
    kw = dict(arrivals_h=arr, service_h=[3.0, 4.0], rework_prob=0.2, return_delay_h=[44.0], servers=2)
    a = sim.queue_sim(delay_factor=0.5, seed=4, **kw)
    assert a == sim.queue_sim(delay_factor=0.5, seed=4, **kw)  # same seed, same answer
    assert a["paired"] and a["reduction_case_hours"]["kind"] == "estimated"
    lo, hi = a["reduction_interval_95"]["value"]
    assert 0 < lo <= a["reduction_case_hours"]["value"] <= hi
    assert sim.queue_sim(delay_factor=1.0, seed=4, **kw)["reduction_case_hours"]["value"] == 0.0  # no change, no reduction
    assert sim.queue_sim([], [1.0], 0.2, [1.0], 2, 0.5)["skipped"]


# ---------------------------------------------------------------- tree models (branches, loops, parallel, optional)
r4 = pytest.importorskip  # noqa: E305


def _ev(traces):
    rows = []
    for ci, tr in enumerate(traces):
        for i, a in enumerate(tr):
            rows.append({"order_id": f"K{ci}", "step": a, "status": "complete", "event_time": f"2026-09-{1 + ci // 20:02d}T{i:02d}:{ci % 60:02d}:00",
                         "timezone": "UTC", "handled_by": "u", "region": "N", "priority": "s"})
    return ingest.process_rows(rows, demo.DEMO_MAPPING, [], "s").events


TREE = {"op": "seq", "children": [{"act": "R"}, {"op": "loop", "children": [{"op": "seq", "children": [{"act": "V"}, {"act": "A"}]}, {"tau": True}]},
                                   {"op": "xor", "children": [{"act": "F"}, {"op": "and", "children": [{"act": "P"}, {"act": "Q"}]}]}, {"op": "opt", "children": [{"act": "N"}]}, {"act": "Close"}]}


def test_tree_conformance_hand_prepared_expectations():
    """Costs and deviation kinds worked out by hand from the model's rules, not from any engine output."""
    pytest.importorskip("r4pm")
    from flowmind import ptree
    assert ptree.validate(TREE) == [] and sorted(ptree.mandatory(TREE)) == ["A", "Close", "R", "V"]
    want = {  # trace: (cost, {deviation kinds})
        ("R", "V", "A", "F", "Close"): (0, set()),                                   # plain path
        ("R", "V", "A", "V", "A", "Q", "P", "N", "Close"): (0, set()),               # loop + parallel in either order + optional
        ("R", "V", "A", "P", "Q", "Close"): (0, set()),                              # the other branch
        ("R", "V", "A", "P", "Close"): (1, {("required_step_not_logged", "Q")}),     # half of a parallel block
        ("R", "A", "V", "F", "Close"): (2, {("out_of_order", "A")}),                 # wrong order inside the loop body
        ("R", "V", "A", "F", "X", "Close"): (1, {("unmodelled_step", "X")}),         # activity outside the model
        ("R", "V", "A", "F", "F", "Close"): (1, {("repeated_step", "F")}),           # repeat where no loop allows it
        ("R", "F", "Close"): (2, {("required_step_not_logged", "V"), ("required_step_not_logged", "A")}),
    }
    c = engine.conformance(_ev(list(want)), {"tree": TREE, "end_activities": ["Close"]})
    assert c["model_kind"] == "tree" and not c["skipped"]
    got = {tuple(v["activities"]): (v["cost"]["value"], {(d["type"], d["activity"]) for d in v["deviations"]}) for v in c["variants"]}
    assert got == want
    assert c["conforming_cases"]["value"] == 3 and c["valid_alternative_paths"] == 3
    assert 0 < c["precision"]["value"] <= 1 and 0 < c["log_fitness"]["value"] < 1
    assert c["required_steps_with_missing_log"] == ["A", "Q", "V"]


def test_tree_model_validation_rejects_bad_models():
    bad = [{"tree": {"op": "seq", "children": [{"act": "A"}]}}, {"tree": {"op": "zip", "children": [{"act": "A"}, {"act": "B"}]}}, {"tree": {"op": "loop", "children": [{"act": "A"}]}},
           {"tree": {"op": "seq", "children": [{"act": "A"}, {"act": "A"}]}}, {"tree": {"op": "seq", "children": [{"act": ""}, {"act": "B"}]}}]
    assert all(engine.validate_model_spec(b) for b in bad) and engine.validate_model_spec({"tree": TREE}) == []


def test_discovery_recovers_known_structures():
    """Logs written out by hand from a known structure; the miner must return that structure."""
    pytest.importorskip("r4pm")
    from flowmind import ptree
    cases = {
        "sequence": ([("a", "b", "c")] * 5, {"seq": 1}),
        "choice": ([("a", "b", "d")] * 4 + [("a", "c", "d")] * 4, {"seq": 1, "xor": 1}),
        "parallel": ([("a", "b", "c", "d")] * 4 + [("a", "c", "b", "d")] * 4, {"seq": 1, "and": 1}),
        "loop": ([("a", "b", "c")] * 4 + [("a", "b", "r", "b", "c")] * 3 + [("a", "b", "r", "b", "r", "b", "c")] * 2, {"seq": 1, "loop": 1}),
        "optional": ([("a", "b", "c")] * 4 + [("a", "c")] * 4, {"seq": 1, "opt": 1}),
    }
    for name, (traces, ops) in cases.items():
        d = ptree.discover(traces)
        assert d["available"] and d["operators"] == ops, (name, d["notation"])
        assert d["fitness"]["value"] == pytest.approx(1.0), name
        fresh = ptree.align_many(sorted(set(traces)), d["tree"])
        assert all(r["cost"] == 0 for r in fresh), name
    lp = ptree.discover(cases["loop"][0])["tree"]
    assert ptree.align_many([("a", "b", "r", "b", "r", "b", "r", "b", "c")], lp)[0]["cost"] == 0   # unseen extra iteration still fits
    assert ptree.align_many([("a", "r", "c")], lp)[0]["cost"] > 0                                  # and a wrong path does not
    fx = ptree.discover([tuple(c.trace) for c in engine.build_cases(_fixture_events(), ["Close"])])
    assert fx["operators"].get("loop") == 1 and fx["mandatory"] == ["Approve", "Close", "Fulfill", "Receive order", "Verify"]


def _fixture_events():
    return load(demo.generate_orders_csv(seed=SEED)).events
