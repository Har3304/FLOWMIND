"""Render docs/REQUIREMENTS_MATRIX.md from docs/requirements.json and print the counts."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
J = json.loads((root / "docs/requirements.json").read_text())
R = J["requirements"]


def stats(rows):
    c = lambda f: sum(1 for r in rows if f(r))  # noqa: E731
    return {"N": len(rows), "I": c(lambda r: r["implementation"] == "implemented"), "V": c(lambda r: r["implementation"] == "implemented" and r["verification"] == "pass"),
            "partial": c(lambda r: r["implementation"] == "partial"), "missing": c(lambda r: r["implementation"] == "missing"), "failed": c(lambda r: r["verification"] == "fail"),
            "blocked": c(lambda r: r["verification"] == "blocked"), "not_run": c(lambda r: r["verification"] == "not run")}


orig = [r for r in R if r["id"][0] == "R" and int(r["id"][2:]) < 200]
new = [r for r in R if r["id"][0] == "R" and int(r["id"][2:]) >= 200]
added = [r for r in R if r["id"][0] == "A"]
C = {"all": stats(R), "original 90": stats(orig), "added 19 Dec (advanced brief)": stats(new), "added by the audit": stats(added), **{p: stats([r for r in R if r["priority"] == p]) for p in ("critical", "core", "enhancement")}}
J["counts"] = C
(root / "docs/requirements.json").write_text(json.dumps(J, indent=1))
md = ["# Requirements matrix", "", f"Self-assessed at commit `{J['commit']}`; see AUDIT_REPORT.md for the fresh-context audit of these claims. Statuses: implementation = implemented / partial / missing; verification = pass / fail / not run / blocked. A mock never counts as live verification.", "",
      "## Denominator", f"The first register had 90 requirements (R-001 to R-124) and was written after the first build. It is preserved. {len(new)} requirements (R-201 to R-294) were added for the advanced brief of 19 December. The audit found four omitted requirements, added as A-01 to A-04. Total {len(R)}. Nothing was removed. Classifications below follow the audit; where a defect was fixed afterwards the row says so and says it was not re-audited. One item stays enumerated as not applicable (R-091, OMNI adapter).", "",
      "## Audit trail of reclassified original requirements", "", "| ID | Was | Now | Reason |", "|---|---|---|---|"]
md += [f"| {t['id']} | {t['from']} | {t['to']} | {t['why']} |" for t in J.get("trail", [])]
md += ["", "## Counts", "", "| Level | N | Implemented I | Verified V | Partial | Missing | Failed | Blocked | Not run |", "|---|---|---|---|---|---|---|---|---|"]
md += [f"| {k} | {v['N']} | {v['I']} | {v['V']} | {v['partial']} | {v['missing']} | {v['failed']} | {v['blocked']} | {v['not_run']} |" for k, v in C.items()]
md += ["", "## Register", "", "| ID | § | Priority | Requirement | Implementation | Verification | Environment | Evidence | Limitation |", "|---|---|---|---|---|---|---|---|---|"]
md += [f"| {r['id']} | {r['section']} | {r['priority']} | {r['requirement']} | {r['implementation']} | {r['verification']} | {r['environment']} | {r['evidence'].replace('|', '/')} | {r['limitation']} |" for r in R]
(root / "docs/REQUIREMENTS_MATRIX.md").write_text("\n".join(md) + "\n")
print(json.dumps(C))
