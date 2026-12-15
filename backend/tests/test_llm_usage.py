"""AI FinOps: every LLM call is counted (tokens, latency, cache) in memory, never its content;
identical explanation requests are served from the cache without a new call."""
import pytest
from fastapi.testclient import TestClient

from app.llm.provider import ClaudeProvider, GeminiProvider, OllamaProvider, _usage
from app.llm.usage import LRUCache, UsageMeter, meter
from app.main import app
from tests.test_explain import OUTSIDE_WADI, FakeProvider, by_metric, project, run
from tests.test_explain import provider  # noqa: F401  fixture

client = TestClient(app)


class CountingProvider(FakeProvider):
    model = "fake-1"

    def generate_structured(self, system, prompt, schema, **kw):
        out = super().generate_structured(system, prompt, schema, **kw)
        self.last_usage = {"input_tokens": len(prompt) // 4, "output_tokens": 42}
        return out


def test_meter_totals_and_no_content():
    m = UsageMeter(max_records=2)
    m.record(provider="p", model="x", purpose="explain", input_tokens=100, output_tokens=20, latency_ms=12.34)
    m.record(provider="p", model="x", purpose="explain", input_tokens=0, output_tokens=0, cached=True)
    m.record(provider="p", model="x", purpose="explain", ok=False)
    s = m.summary()
    assert s["calls"] == 3 and s["cached"] == 1 and s["input_tokens"] == 100 and s["output_tokens"] == 20
    assert s["by_model"]["p/x"]["failed"] == 1 and len(s["last"]) == 2  # bounded
    assert set(s["last"][0]) == {"at", "provider", "model", "purpose", "input_tokens", "output_tokens",
                                 "latency_ms", "cached", "ok"}


def test_lru_cache_evicts_the_oldest():
    c = LRUCache(maxsize=2)
    c.put("a", 1); c.put("b", 2); c.get("a"); c.put("c", 3)
    assert c.get("b") is None and c.get("a") == 1 and c.get("c") == 3


def test_sdk_usage_objects_are_read():
    class U:
        input_tokens, output_tokens = 120, 30
    assert _usage(U(), "input_tokens", "output_tokens") == {"input_tokens": 120, "output_tokens": 30}
    assert _usage(None, "a", "b") is None
    for cls in (ClaudeProvider, GeminiProvider, OllamaProvider):
        assert hasattr(cls, "last_usage")


def test_second_identical_check_uses_the_cache(provider):
    p = provider(CountingProvider(write=lambda f: "شرح قصير."))
    geom = OUTSIDE_WADI
    first = run(geom, street_width_m=20)
    second = run(geom, street_width_m=20)
    assert len(p.prompts) == 1  # one real call for two identical checks
    s = client.get("/api/usage").json()
    assert s["calls"] == 2 and s["cached"] == 1 and s["cache_hit_rate"] == 0.5
    real = [r for r in s["last"] if not r["cached"]][0]
    assert real["provider"] == "fake" and real["model"] == "fake-1" and real["output_tokens"] == 42
    assert real["input_tokens"] > 0 and real["purpose"] == "explain" and real["ok"]
    assert "شرح" not in str(s)  # never the answer (or the prompt)
    # the cached answer still goes through the same checks and gives the same explanations
    assert {m: x["explanation"] for m, x in by_metric(first).items()} == \
           {m: x["explanation"] for m, x in by_metric(second).items()}
    assert "الذاكرة المؤقتة" in second["trail"][4]["detail"]


def test_different_facts_are_not_served_from_the_cache(provider):
    p = provider(CountingProvider(write=lambda f: "شرح قصير."))
    geom = OUTSIDE_WADI
    run(geom, project(setbacks={"side": 1}), street_width_m=20)
    run(geom, project(setbacks={"side": 3}), street_width_m=20)
    assert len(p.prompts) == 2


def test_failed_calls_are_counted(provider):
    provider(CountingProvider(error=RuntimeError("quota")))
    geom = OUTSIDE_WADI
    run(geom, street_width_m=20)
    s = meter.summary()
    assert s["calls"] == 1 and s["by_model"]["fake/fake-1"]["failed"] == 1
