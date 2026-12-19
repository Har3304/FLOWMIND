"""Source parsing and the validation pipeline. Pure functions: no database access here.

Imported content is untrusted: sizes, row counts and field lengths are bounded, XML entities are
refused (defusedxml), and SQL sources are opened read-only with validated identifiers.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from defusedxml import ElementTree as SafeET

from .security import clean_text, pseudonym

REQUIRED = ("case", "activity", "timestamp")


class SourceError(ValueError):
    """Raised for input we refuse to parse at all (too large, malformed, unsafe)."""


@dataclass
class Ev:
    event_id: str
    case_id: str
    case_alias: str
    activity: str
    lifecycle: str
    ts: datetime
    tz: str
    resource_alias: str | None
    attrs: dict
    row_no: int
    seq: int = 0
    quarantined: bool = False


@dataclass
class Issue:
    row_no: int
    disposition: str  # rejected | duplicate | quarantined
    reason: str
    detail: str = ""
    case_alias: str | None = None
    event_id: str | None = None


@dataclass
class Processed:
    events: list[Ev] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    content_hash: str = ""


# ---------------------------------------------------------------- parsing
def parse_csv(data: bytes, max_rows: int) -> tuple[list[str], list[dict]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise SourceError("CSV is not valid UTF-8") from e
    if "\x00" in text:
        raise SourceError("CSV contains NUL bytes")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration as e:
        raise SourceError("CSV is empty") from e
    if len(set(header)) != len(header) or any(not h for h in header):
        raise SourceError("CSV header has empty or repeated column names")
    rows = []
    for i, r in enumerate(reader):
        if i >= max_rows:
            raise SourceError(f"CSV has more than {max_rows} rows")
        if not any(c.strip() for c in r):
            continue
        d = {h: (r[j] if j < len(r) else "") for j, h in enumerate(header)}
        if len(r) > len(header):
            d["__extra_cells__"] = str(len(r) - len(header))
        rows.append(d)
    return header, rows


def parse_xes(data: bytes, max_rows: int) -> tuple[list[str], list[dict]]:
    """XES (IEEE 1849) traces/events into flat rows. Entities and DTDs are refused."""
    rows: list[dict] = []
    cols: dict[str, None] = {"case:concept:name": None}
    try:
        it = SafeET.iterparse(io.BytesIO(data), events=("start", "end"), forbid_dtd=True)
        depth = 0
        case_name = None
        trace_idx = 0
        in_event = in_trace = False
        for ev, el in it:
            tag = el.tag.rsplit("}", 1)[-1]
            if ev == "start":
                depth += 1
                if depth > 12:
                    raise SourceError("XES nesting too deep")
                if tag == "trace":
                    trace_idx += 1
                    case_name = None
                    in_trace = True
                elif tag == "event":
                    in_event = True
                continue
            depth -= 1
            if tag == "event":
                in_event = False
                d = {"case:concept:name": case_name if case_name is not None else f"trace-{trace_idx}"}
                for a in el:
                    k, v = a.get("key"), a.get("value")
                    if k and v is not None:
                        d[k] = v
                        cols[k] = None
                rows.append(d)
                if len(rows) > max_rows:
                    raise SourceError(f"XES has more than {max_rows} events")
                el.clear()
            elif tag == "trace":
                in_trace = False
                el.clear()
            elif tag == "string" and el.get("key") == "concept:name" and in_trace and not in_event and case_name is None:
                case_name = el.get("value")
    except SourceError:
        raise
    except Exception as e:  # defusedxml raises its own family for entities/DTD
        raise SourceError(f"XES rejected: {type(e).__name__}") from e
    return list(cols), rows




_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


def read_sql(url: str, table: str, max_rows: int, allow_dir: Path | None) -> tuple[list[str], list[dict], dict]:
    """Read-only snapshot of one table. SQLite is opened with mode=ro; PostgreSQL uses a read-only transaction."""
    if not _IDENT.match(table):
        raise SourceError("table name must be a plain identifier")
    if url.startswith("sqlite:///"):
        p = Path(url[len("sqlite:///"):]).resolve()
        if allow_dir is not None and allow_dir.resolve() not in p.parents:
            raise SourceError("database path is outside the allowed directory")
        if not p.is_file():
            raise SourceError("database file not found")
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            con.execute("PRAGMA query_only=ON")
            cur = con.execute(f'SELECT * FROM "{table}" LIMIT {int(max_rows) + 1}')  # identifier validated above
            cols = [c[0] for c in cur.description]
            data = cur.fetchall()
        except sqlite3.Error as e:
            raise SourceError(f"query failed: {type(e).__name__}") from e
        finally:
            con.close()
        origin = {"engine": "sqlite", "table": table, "file": p.name}
    elif url.startswith("postgresql"):
        try:
            import psycopg  # optional dependency
        except ImportError as e:
            raise SourceError("PostgreSQL support needs the optional 'postgres' extra") from e
        with psycopg.connect(url, connect_timeout=5) as con:  # pragma: no cover - needs a server
            con.read_only = True
            cur = con.execute(f'SELECT * FROM "{table}" LIMIT {int(max_rows) + 1}')
            cols = [c.name for c in cur.description]
            data = cur.fetchall()
        origin = {"engine": "postgresql", "table": table}
    else:
        raise SourceError("only sqlite:/// and postgresql:// sources are supported")
    if len(data) > max_rows:
        raise SourceError(f"table has more than {max_rows} rows")
    rows = [{c: ("" if v is None else str(v)) for c, v in zip(cols, r, strict=True)} for r in data]
    return cols, rows, origin


XES_MAPPING = {
    "case": "case:concept:name", "activity": "concept:name", "timestamp": "time:timestamp",
    "lifecycle": "lifecycle:transition", "resource": "org:resource", "timezone_column": None,
    "default_timezone": "UTC", "event_id": None, "sequence": None,
    "lifecycle_map": {"complete": "complete", "start": "start"}, "end_activities": [], "attributes": [],
}


def suggest_mapping(columns: list[str]) -> dict:
    """Deterministic name-based suggestion. It is a suggestion: the user confirms it in the preview."""
    low = {c.lower(): c for c in columns}

    def pick(*names):
        for n in names:
            for k, orig in low.items():
                if n == k or n in k:
                    return orig
        return None

    if "concept:name" in low:
        m = dict(XES_MAPPING)
        m["lifecycle"] = low.get("lifecycle:transition")
        m["resource"] = low.get("org:resource")
        return m
    used = set()

    def take(*names):
        c = pick(*names)
        if c in used:
            return None
        if c:
            used.add(c)
        return c

    return {
        "case": take("case", "order_id", "order", "ticket", "request"),
        "timestamp": take("timestamp", "event_time", "time", "date"),
        "activity": take("activity", "step", "task", "event", "action"),
        "lifecycle": take("lifecycle", "status", "transition"),
        "timezone_column": take("timezone", "tz"),
        "resource": take("resource", "handled_by", "user", "agent", "owner"),
        "event_id": take("event_id", "eventid"),
        "sequence": take("sequence", "seq"),
        "default_timezone": "UTC",
        "lifecycle_map": {"complete": "complete", "completed": "complete", "start": "start", "started": "start"},
        "end_activities": [],
        "attributes": [],
    }


# ---------------------------------------------------------------- validation
_FMTS = ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M")


def parse_ts(raw: str, tzname: str) -> tuple[datetime | None, str]:
    """Return (utc datetime, reason). Offsets in the value win; otherwise the named zone applies."""
    s = raw.strip()
    if not s:
        return None, "missing_required:timestamp"
    dt = None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        for f in _FMTS:
            try:
                dt = datetime.strptime(s, f)
                break
            except ValueError:
                continue
    if dt is None:
        return None, "timestamp_unparseable"
    if dt.tzinfo is None:
        try:
            zone = ZoneInfo(tzname)
        except (ZoneInfoNotFoundError, ValueError, KeyError):
            return None, "timezone_unknown"
        a = dt.replace(tzinfo=zone, fold=0)
        b = dt.replace(tzinfo=zone, fold=1)
        if a.utcoffset() != b.utcoffset():
            return None, "local_time_ambiguous_dst"
        if a.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != dt:
            return None, "local_time_nonexistent_dst"
        dt = a
    out = dt.astimezone(timezone.utc)
    if not (datetime(1990, 1, 1, tzinfo=timezone.utc) <= out <= datetime.now(timezone.utc) + timedelta(days=366)):
        return None, "timestamp_out_of_range"
    return out, ""


def validate_mapping(mapping: dict, columns: list[str]) -> list[str]:
    errs = []
    for k in REQUIRED:
        if not mapping.get(k):
            errs.append(f"mapping.{k} is required")
    for k in ("case", "activity", "timestamp", "lifecycle", "timezone_column", "resource", "event_id", "sequence"):
        c = mapping.get(k)
        if c and c not in columns:
            errs.append(f"mapping.{k} refers to unknown column '{c}'")
    for c in mapping.get("attributes") or []:
        if c not in columns:
            errs.append(f"attribute column '{c}' not found")
    return errs


def process_rows(rows: list[dict], mapping: dict, corrections: list[dict], secret: str, max_field: int = 400) -> Processed:
    """Rows -> validated events. Corrections are replayed on every (re)processing, so they are reversible.

    Correction kinds: {"kind":"tie_order","case_alias":..,"event_ids":[..]} and {"kind":"drop_row","row_no":n}.
    """
    out = Processed()
    lc_map = {str(k).lower(): v for k, v in (mapping.get("lifecycle_map") or {}).items()}
    default_tz = mapping.get("default_timezone") or "UTC"
    dropped = {c["row_no"] for c in corrections if c.get("kind") == "drop_row"}
    tie_orders = {c["case_alias"]: c["event_ids"] for c in corrections if c.get("kind") == "tie_order"}
    seen: dict[str, tuple] = {}
    by_case: dict[str, list[Ev]] = {}
    seq_vals: dict[str, float] = {}
    for row_no, r in enumerate(rows, start=1):
        if row_no in dropped:
            out.issues.append(Issue(row_no, "rejected", "dropped_by_correction"))
            continue
        if "__extra_cells__" in r:
            out.issues.append(Issue(row_no, "rejected", "malformed_row", f"{r['__extra_cells__']} cells beyond the header"))
            continue
        case = clean_text(str(r.get(mapping["case"], "")), max_field)
        act = clean_text(str(r.get(mapping["activity"], "")), max_field)
        if not case:
            out.issues.append(Issue(row_no, "rejected", "missing_required:case"))
            continue
        alias = pseudonym(secret, case, "C")
        if not act:
            out.issues.append(Issue(row_no, "rejected", "missing_required:activity", case_alias=alias))
            continue
        tzname = (r.get(mapping.get("timezone_column") or "", "") or "").strip() or default_tz
        ts, why = parse_ts(str(r.get(mapping["timestamp"], "")), tzname)
        if ts is None:
            out.issues.append(Issue(row_no, "rejected", why, case_alias=alias))
            continue
        lc = "complete"
        if mapping.get("lifecycle"):
            raw_lc = str(r.get(mapping["lifecycle"], "")).strip().lower()
            if raw_lc:
                lc = lc_map.get(raw_lc, "")
                if lc not in ("start", "complete"):
                    out.issues.append(Issue(row_no, "rejected", "lifecycle_unknown", clean_text(raw_lc, 40), alias))
                    continue
        res_raw = clean_text(str(r.get(mapping.get("resource") or "", "") or ""), max_field)
        res = pseudonym(secret, res_raw, "R", 4) if res_raw else None
        content = (case, act, lc, ts.isoformat(), res_raw)
        src_id = clean_text(str(r.get(mapping.get("event_id") or "", "") or ""), 64)
        eid = src_id or hashlib.sha256("\x1f".join(content).encode()).hexdigest()[:20]
        if eid in seen:
            if seen[eid] == content:
                out.issues.append(Issue(row_no, "duplicate", "duplicate_exact", "same content as an earlier row", alias, eid))
            else:
                out.issues.append(Issue(row_no, "duplicate", "duplicate_id_conflict", "event ID reused with different content; first kept", alias, eid))
            continue
        seen[eid] = content
        attrs = {a: clean_text(str(r.get(a, "")), 80) for a in (mapping.get("attributes") or [])}
        e = Ev(eid, case, alias, act, lc, ts, tzname, res, attrs, row_no)
        if mapping.get("sequence"):
            try:
                seq_vals[eid] = float(r.get(mapping["sequence"], ""))
            except ValueError:
                pass
        by_case.setdefault(case, []).append(e)

    n_quarantined_cases = 0
    for _case, evs in by_case.items():
        alias = evs[0].case_alias
        evs.sort(key=lambda e: (e.ts, seq_vals.get(e.event_id, 0.0), e.event_id))
        # An ambiguous tie: two completion events of different activities at the same instant with
        # nothing to order them. Row order is not evidence of process order.
        tied: list[Ev] = []
        comp = [e for e in evs if e.lifecycle == "complete"]
        for a, b in zip(comp, comp[1:], strict=False):
            if a.ts == b.ts and a.activity != b.activity and seq_vals.get(a.event_id) == seq_vals.get(b.event_id):
                tied += [a, b]
        if tied:
            order = tie_orders.get(alias)
            ids = {e.event_id for e in tied}
            if order and ids <= set(order):
                rank = {eid: i for i, eid in enumerate(order)}
                evs.sort(key=lambda e: (e.ts, rank.get(e.event_id, -1), e.event_id))
            else:
                n_quarantined_cases += 1
                for e in evs:
                    e.quarantined = True
                for e in {id(t): t for t in tied}.values():
                    out.issues.append(Issue(e.row_no, "quarantined", "ambiguous_tie", "same timestamp as another activity in this case", alias, e.event_id))
        for i, e in enumerate(evs):
            e.seq = i
        out.events.extend(evs)

    h = hashlib.sha256()
    for e in sorted(out.events, key=lambda e: e.event_id):
        h.update(f"{e.event_id}|{e.case_alias}|{e.activity}|{e.lifecycle}|{e.ts.isoformat()}|{e.seq}|{int(e.quarantined)}\n".encode())
    out.content_hash = h.hexdigest()
    reasons: dict[str, int] = {}
    for i in out.issues:
        reasons[i.reason] = reasons.get(i.reason, 0) + 1
    out.stats = {
        "rows_read": len(rows),
        "events_accepted": len(out.events),
        "rows_rejected": sum(1 for i in out.issues if i.disposition == "rejected"),
        "rows_duplicate": sum(1 for i in out.issues if i.disposition == "duplicate"),
        "cases_total": len(by_case),
        "cases_quarantined": n_quarantined_cases,
        "issue_reasons": reasons,
        "timezones": sorted({e.tz for e in out.events}),
        "default_timezone_applied": default_tz,
    }
    return out
