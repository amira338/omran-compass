"""LLM usage meter and explanation cache (AI FinOps). In memory only, cleared when the server stops.

Each call records: provider, model, purpose, input/output tokens (when the SDK reports them),
latency, whether it came from the cache, and whether it succeeded. Never the prompt or the answer.
GET /api/usage shows the totals and the last calls.
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict, deque
from datetime import datetime, timezone

MAX_RECORDS = 500


class UsageMeter:
    def __init__(self, max_records: int = MAX_RECORDS):
        self._lock = threading.Lock()
        self.records: deque[dict] = deque(maxlen=max_records)
        self.totals: dict[str, dict] = {}

    def record(self, *, provider: str, model: str | None, purpose: str, input_tokens: int | None = None,
               output_tokens: int | None = None, latency_ms: float = 0.0, cached: bool = False,
               ok: bool = True) -> dict:
        rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": provider, "model": model,
               "purpose": purpose, "input_tokens": input_tokens, "output_tokens": output_tokens,
               "latency_ms": round(latency_ms, 1), "cached": cached, "ok": ok}
        with self._lock:
            self.records.append(rec)
            t = self.totals.setdefault(f"{provider}/{model}", {"calls": 0, "cached": 0, "failed": 0,
                                                               "input_tokens": 0, "output_tokens": 0,
                                                               "latency_ms": 0.0})
            t["calls"] += 1
            t["cached"] += cached
            t["failed"] += not ok
            t["input_tokens"] += input_tokens or 0
            t["output_tokens"] += output_tokens or 0
            t["latency_ms"] = round(t["latency_ms"] + rec["latency_ms"], 1)
        return rec

    def summary(self, last: int = 50) -> dict:
        with self._lock:
            calls = sum(t["calls"] for t in self.totals.values())
            cached = sum(t["cached"] for t in self.totals.values())
            return {
                "calls": calls, "cached": cached, "cache_hit_rate": round(cached / calls, 3) if calls else None,
                "input_tokens": sum(t["input_tokens"] for t in self.totals.values()),
                "output_tokens": sum(t["output_tokens"] for t in self.totals.values()),
                "by_model": {k: dict(v) for k, v in self.totals.items()},
                "last": list(self.records)[-last:],
                "note": "In memory only: counts and timings, never prompts or answers.",
            }

    def reset(self) -> None:
        with self._lock:
            self.records.clear()
            self.totals.clear()


class LRUCache:
    def __init__(self, maxsize: int = 256):
        self.maxsize = maxsize
        self._d: OrderedDict[str, object] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str):
        with self._lock:
            if key not in self._d:
                return None
            self._d.move_to_end(key)
            return self._d[key]

    def put(self, key: str, value) -> None:
        with self._lock:
            self._d[key] = value
            self._d.move_to_end(key)
            while len(self._d) > self.maxsize:
                self._d.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._d.clear()

    def __len__(self) -> int:
        return len(self._d)


meter = UsageMeter()
explanation_cache = LRUCache()


def cache_key(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def metered_structured(provider, purpose: str, system: str, prompt: str, schema, **kw):
    """provider.generate_structured, timed and counted. Tokens come from provider.last_usage when set."""
    t0 = time.perf_counter()
    name, model = getattr(provider, "name", "llm"), getattr(provider, "model", None)
    provider.last_usage = None
    provider.last_model = None
    try:
        out = provider.generate_structured(system, prompt, schema, **kw)
    except Exception:
        meter.record(provider=name, model=model, purpose=purpose, latency_ms=(time.perf_counter() - t0) * 1000,
                     ok=False)
        raise
    u = getattr(provider, "last_usage", None) or {}
    model = getattr(provider, "last_model", None) or model  # the fallback model, when that one answered
    meter.record(provider=name, model=model, purpose=purpose, input_tokens=u.get("input_tokens"),
                 output_tokens=u.get("output_tokens"), latency_ms=(time.perf_counter() - t0) * 1000,
                 ok=out is not None)
    return out
