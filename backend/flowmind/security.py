from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets

ROLE_RANK = {"viewer": 1, "presenter": 1, "analyst": 2, "reviewer": 3, "admin": 4}


def new_token() -> str:
    return "fm_" + secrets.token_urlsafe(32)


def hash_token(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def pseudonym(secret: str, value: str, prefix: str, n: int = 6) -> str:
    """Keyed, workspace-scoped alias. Stable within a workspace, unlinkable across workspaces."""
    d = hmac.new(secret.encode(), value.encode("utf-8", "replace"), hashlib.sha256).hexdigest()
    return f"{prefix}-{d[:n].upper()}"


def stable_hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(v) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    s = "" if v is None else str(v)
    if s.startswith(_FORMULA):
        return "'" + s
    return s


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(v: str, limit: int) -> str:
    return _CTRL.sub("", v).strip()[:limit]


_SECRET_PAT = re.compile(r"(fm_[A-Za-z0-9_\-]{8,}|hf_[A-Za-z0-9]{8,}|gsk_[A-Za-z0-9]{8,}|Bearer\s+[A-Za-z0-9_\-\.]{8,})")


def redact(text: str) -> str:
    """Used for logs and stored error strings."""
    return _SECRET_PAT.sub("[redacted]", text)
