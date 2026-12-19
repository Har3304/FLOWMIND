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


class RateLimiter:
    """In-memory sliding window per key. Per process: adequate for one server, not for a cluster."""

    def __init__(self):
        import threading
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_s: float = 60.0, count: bool = True) -> bool:
        """Record a hit; return False when the limit is already reached."""
        import time
        t = time.monotonic()
        with self._lock:
            xs = [x for x in self._hits.get(key, []) if t - x < window_s]
            ok = len(xs) < limit
            if ok and count:
                xs.append(t)
            self._hits[key] = xs
            if len(self._hits) > 20000:  # bound memory under a flood of distinct keys
                self._hits = {k: v for k, v in self._hits.items() if v and t - v[-1] < window_s}
            return ok

    def reset(self):
        with self._lock:
            self._hits.clear()


LIMITS = RateLimiter()
