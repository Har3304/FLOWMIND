"""Process trees: the model class for discovery and conformance.

Node forms: {"act": name} | {"tau": True} | {"op": "seq"|"xor"|"and"|"loop"|"opt", "children": [...]}.
`loop` has children [body, redo]; `opt` has one child. Discovery and Petri-net alignment use r4pm
(MIT/Apache-2.0). PM4Py is not used. Unsupported: duplicate labels with different meaning, inclusive
choice, interleaving, data-dependent guards, object-centric models, time or resource constraints.
"""
from __future__ import annotations

OPS = {"seq": "→", "xor": "×", "and": "∧", "loop": "↺", "opt": "?"}


def from_steps(steps: list[dict]) -> dict:
    kids = [{"act": s["activity"]} if s.get("required", True) else {"op": "opt", "children": [{"act": s["activity"]}]} for s in steps]
    return kids[0] if len(kids) == 1 else {"op": "seq", "children": kids}


def spec_tree(spec: dict) -> dict:
    return spec["tree"] if spec.get("tree") else from_steps(spec.get("steps") or [])


def is_sequence_spec(spec: dict) -> bool:
    return not spec.get("tree")


def validate(node, depth: int = 0) -> list[str]:
    if depth > 12:
        return ["model is nested too deeply"]
    if not isinstance(node, dict):
        return ["model node must be an object"]
    if "act" in node:
        return [] if isinstance(node["act"], str) and node["act"].strip() and len(node["act"]) <= 200 else ["activity name must be a non-empty string"]
    if node.get("tau") is True:
        return []
    op, kids = node.get("op"), node.get("children")
    if op not in OPS or not isinstance(kids, list) or not kids:
        return [f"unknown or empty operator '{op}'"]
    if op == "opt" and len(kids) != 1:
        return ["'opt' takes exactly one child"]
    if op == "loop" and len(kids) != 2:
        return ["'loop' takes a body and a redo part"]
    if op in ("seq", "xor", "and") and len(kids) < 2:
        return [f"'{op}' needs at least two children"]
    if len(kids) > 40:
        return ["too many children"]
    return [e for k in kids for e in validate(k, depth + 1)]


def activities(node) -> list[str]:
    if "act" in node:
        return [node["act"]]
    return [a for k in node.get("children", []) for a in activities(k)]


def mandatory(node) -> set[str]:
    """Activities that occur in every accepted trace."""
    if "act" in node:
        return {node["act"]}
    if node.get("tau"):
        return set()
    op, kids = node["op"], node["children"]
    if op in ("seq", "and"):
        return set().union(*(mandatory(k) for k in kids))
    if op == "xor":
        sets = [mandatory(k) for k in kids]
        return set.intersection(*sets)
    if op == "loop":
        return mandatory(kids[0])
    return set()


def notation(node) -> str:
    if "act" in node:
        return node["act"]
    if node.get("tau"):
        return "τ"
    if node["op"] == "opt":
        return f"?( {notation(node['children'][0])} )"
    return f"{OPS[node['op']]}( " + ", ".join(notation(k) for k in node["children"]) + " )"


def operators(node) -> dict[str, int]:
    out: dict[str, int] = {}

    def walk(n):
        if "op" in n:
            out[n["op"]] = out.get(n["op"], 0) + 1
            for k in n["children"]:
                walk(k)

    walk(node)
    return out


def to_net(tree: dict) -> dict:
    """Accepting Petri net in r4pm's JSON form."""
    places: list[dict] = []
    trans: list[dict] = []

    def place() -> int:
        places.append({})
        return len(places) - 1

    def t(label, i, o):
        trans.append({"label": label, "inputs": [[x, 1] for x in i], "outputs": [[x, 1] for x in o]})

    def build(n, a, b):
        if "act" in n:
            t(n["act"], [a], [b])
        elif n.get("tau"):
            t(None, [a], [b])
        elif n["op"] == "seq":
            cur = a
            for i, k in enumerate(n["children"]):
                nxt = b if i == len(n["children"]) - 1 else place()
                build(k, cur, nxt)
                cur = nxt
        elif n["op"] == "xor":
            for k in n["children"]:
                build(k, a, b)
        elif n["op"] == "opt":
            build(n["children"][0], a, b)
            t(None, [a], [b])
        elif n["op"] == "and":
            ins, outs = [], []
            for k in n["children"]:
                i, o = place(), place()
                build(k, i, o)
                ins.append(i)
                outs.append(o)
            t(None, [a], ins)
            t(None, outs, [b])
        elif n["op"] == "loop":
            s, e = place(), place()
            t(None, [a], [s])
            build(n["children"][0], s, e)
            build(n["children"][1], e, s)
            t(None, [e], [b])

    start, end = place(), place()
    build(tree, start, end)
    return {"places": places, "transitions": trans, "initial_marking": {str(start): 1}, "final_marking": {str(end): 1}}


def from_r4pm(node: dict) -> dict:
    if "Leaf" in node:
        lab = node["Leaf"]["activity_label"]
        return {"tau": True} if lab == "Tau" else {"act": lab["Activity"]}
    o = node["Operator"]
    kids = [from_r4pm(k) for k in o["children"]]
    op = {"Sequence": "seq", "ExclusiveChoice": "xor", "Concurrency": "and", "Loop": "loop"}.get(o["operator_type"])
    if op is None:
        raise ValueError(f"unsupported operator {o['operator_type']}")
    if op == "xor":  # ×(x, τ) reads better as optional
        real = [k for k in kids if not k.get("tau")]
        if len(real) < len(kids):
            inner = real[0] if len(real) == 1 else {"op": "xor", "children": real}
            return {"op": "opt", "children": [inner]} if real else {"tau": True}
    if op == "loop" and len(kids) > 2:
        kids = [kids[0], {"op": "xor", "children": kids[1:]}]
    return {"op": op, "children": kids}


def have_r4pm() -> bool:
    try:
        import r4pm  # noqa: F401
        return True
    except ImportError:
        return False


def discover(traces: list[tuple[str, ...]], noise: float = 0.0) -> dict:
    """Inductive Miner (r4pm). Returns {"available": False, ...} when r4pm is not installed."""
    if not have_r4pm():
        return {"available": False, "reason": "Model discovery needs the r4pm package, which is not installed."}
    if not traces:
        return {"available": False, "reason": "No completed cases to mine."}
    import r4pm
    from r4pm import conformance as rc

    lists = [list(t) for t in traces]
    h = r4pm.import_item_from_json("EventLogActivityProjection", rc._projection(lists))
    try:
        raw = r4pm.bindings.discover_inductive_tree(log=h, miner={"kind": "log", "noise_threshold": float(noise)})
        tree = from_r4pm(raw["root"])
    except Exception as e:  # a discovery failure is reported, never fatal
        return {"available": False, "reason": f"discovery failed: {type(e).__name__}"}
    finally:
        try:
            r4pm.remove_item(h)
        except Exception:
            pass
    q = quality(lists, tree)
    return {"available": True, "algorithm": f"Inductive Miner (r4pm), noise threshold {noise}", "tree": tree, "notation": notation(tree),
            "operators": operators(tree), "mandatory": sorted(mandatory(tree)), **q}


def quality(lists: list[list[str]], tree: dict) -> dict:
    from r4pm import conformance as rc

    net = to_net(tree)
    out = {"fitness": None, "precision": None}
    try:
        f = rc.fitness(lists, net, progress=False)
        out["fitness"] = {"kind": "calculated", "value": float(f["log_fitness"]), "unit": "ratio", "source": "r4pm alignment-based log fitness"}
        out["fitting_traces"] = {"kind": "calculated", "value": float(f["percentage_of_fitting_traces"]) / 100, "unit": "ratio", "source": "share of cases with zero-cost alignment"}
    except Exception:
        pass
    try:
        out["precision"] = {"kind": "calculated", "value": float(rc.precision(lists, net, progress=False)), "unit": "ratio", "source": "r4pm escaping-edges precision"}
    except Exception:
        pass
    return out


def align_many(traces: list[tuple[str, ...]], tree: dict) -> list[dict] | None:
    """Optimal alignments on the tree's Petri net (r4pm A*). None when r4pm is missing or the search fails."""
    if not have_r4pm():
        return None
    from r4pm import conformance as rc

    try:
        res = rc.alignments([list(t) for t in traces], to_net(tree), num_threads=1, progress=False)
    except Exception:
        return None
    out = []
    for r in res:
        if r is None:
            return None
        moves = [(a, b) for a, b in r["alignment"] if not (a == ">>" and b is None) and b is not None]
        out.append({"moves": moves, "cost": int(r["cost"]), "fitness": float(r["fitness"])})
    return out
