"""Model-provider adapter: Hugging Face first, Groq and Ollama optional, replay for tests, offline by default.

Output from a model is untrusted text and is always typed `model_suggestion`. Keys stay server-side.
Unknown prices stay unknown (cost None). Ceilings, cooldown and bounded retries are enforced here.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass

import httpx

from .config import Settings, get_settings
from .security import redact


class ProviderUnavailable(Exception):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: float
    cost_usd: float | None  # None = price unknown
    source: str  # live | replay


ENDPOINTS = {
    "huggingface": "https://router.huggingface.co/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "ollama": "http://localhost:11434/api/chat",
}


class LLMClient:
    def __init__(self, settings: Settings | None = None, transport: httpx.BaseTransport | None = None):
        self.s = settings or get_settings()
        self.transport = transport
        self.tokens_used = 0
        self.cost_used = 0.0
        self.cooldown_until = 0.0
        self.calls = 0
        self._lock = threading.Lock()

    def status(self) -> dict:
        p = self.s.llm_provider
        configured = p == "replay" or (p in ENDPOINTS and bool(self.s.llm_model) and (p == "ollama" or bool(self.s.llm_api_key)))
        return {"provider": p, "model": self.s.llm_model or None, "configured": bool(configured), "available": bool(configured) and time.time() >= self.cooldown_until,
                "cooling_down": time.time() < self.cooldown_until, "tokens_used": self.tokens_used, "token_ceiling": self.s.llm_token_ceiling,
                "cost_used_usd": self.cost_used, "cost_ceiling_usd": self.s.llm_cost_ceiling_usd,
                "price_known": self.s.llm_price_in_per_mtok is not None and self.s.llm_price_out_per_mtok is not None}

    def complete(self, system: str, user: str, cancel: threading.Event | None = None) -> LLMResult:
        s = self.s
        p = s.llm_provider
        if p == "offline":
            raise ProviderUnavailable("offline mode: no model provider is called")
        if p == "replay":
            key = hashlib.sha256((system + "\x1f" + user).encode()).hexdigest()[:16]
            f = s.llm_replay_dir / f"{key}.json"
            if not f.is_file():
                raise ProviderUnavailable(f"no recorded response for prompt {key}")
            d = json.loads(f.read_text())
            return LLMResult(d["text"], "replay", d.get("model", "recorded"), d.get("tokens_in"), d.get("tokens_out"), 0.0, None, "replay")
        if not self.status()["configured"]:
            raise ProviderUnavailable(f"provider '{p}' is not configured")
        with self._lock:
            if time.time() < self.cooldown_until:
                raise ProviderUnavailable("provider is cooling down after repeated failures")
            if self.tokens_used >= s.llm_token_ceiling:
                raise ProviderUnavailable("token ceiling reached")
            if self.cost_used >= s.llm_cost_ceiling_usd:
                raise ProviderUnavailable("cost ceiling reached")
        url = s.llm_base_url or ENDPOINTS[p]
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if p == "ollama":
            body = {"model": s.llm_model, "messages": msgs, "stream": False, "options": {"num_predict": s.llm_max_output_tokens}}
            headers = {}
        else:
            body = {"model": s.llm_model, "messages": msgs, "max_tokens": s.llm_max_output_tokens, "temperature": 0.2}
            headers = {"Authorization": f"Bearer {s.llm_api_key}"}
        last = "unknown error"
        for attempt in range(s.llm_max_retries + 1):
            if cancel is not None and cancel.is_set():
                raise ProviderUnavailable("cancelled")
            t0 = time.perf_counter()
            try:
                with httpx.Client(timeout=s.llm_timeout_s, transport=self.transport) as c:
                    r = c.post(url, json=body, headers=headers)
                self.calls += 1
                if r.status_code in (429, 500, 502, 503, 504):
                    last = f"HTTP {r.status_code}"
                    time.sleep(min(0.2 * (2 ** attempt), 2.0) if self.transport is None else 0)
                    continue
                if r.status_code >= 400:
                    raise ProviderUnavailable(f"provider rejected the request: HTTP {r.status_code}")
                d = r.json()
                if p == "ollama":
                    text, ti, to = d["message"]["content"], d.get("prompt_eval_count"), d.get("eval_count")
                else:
                    text = d["choices"][0]["message"]["content"]
                    u = d.get("usage") or {}
                    ti, to = u.get("prompt_tokens"), u.get("completion_tokens")
                cost = None
                if s.llm_price_in_per_mtok is not None and s.llm_price_out_per_mtok is not None and ti is not None and to is not None:
                    cost = (ti * s.llm_price_in_per_mtok + to * s.llm_price_out_per_mtok) / 1_000_000
                with self._lock:
                    self.tokens_used += (ti or 0) + (to or 0)
                    self.cost_used += cost or 0.0
                return LLMResult(str(text)[:4000], p, s.llm_model, ti, to, (time.perf_counter() - t0) * 1000, cost, "live")
            except ProviderUnavailable:
                raise
            except (httpx.HTTPError, KeyError, ValueError, IndexError) as e:
                last = redact(f"{type(e).__name__}")
        self.cooldown_until = time.time() + s.llm_cooldown_s
        raise ProviderUnavailable(f"provider failed after {s.llm_max_retries + 1} attempts ({last}); cooling down")


_client: LLMClient | None = None


def get_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client


def set_client(c: LLMClient | None):
    global _client
    _client = c


def numbers_supported(text: str, facts: dict) -> bool:
    """Reject a model answer that states a number not present in the facts it was given."""
    import re

    allowed = set()

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v)
        elif isinstance(o, bool):
            return
        elif isinstance(o, (int, float)):
            for nd in (0, 1, 2):
                allowed.add(f"{o:.{nd}f}".rstrip("0").rstrip(".") if nd else str(int(round(o))))
            if 0 <= o <= 1:
                allowed.add(str(int(round(o * 100))))
                allowed.add(f"{o * 100:.1f}".rstrip("0").rstrip("."))
        elif isinstance(o, str):
            allowed.update(re.findall(r"\d+(?:\.\d+)?", o))

    walk(facts)
    return all(n.rstrip("0").rstrip(".") in allowed or n in allowed for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))
