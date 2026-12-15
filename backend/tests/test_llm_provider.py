"""The LLM layer, with no network: the Anthropic client and Ollama's HTTP are faked."""
import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import BaseModel

from app.llm import provider as llm
from app.llm import ClaudeProvider, GeminiProvider, LLMUnavailable, OllamaProvider, get_provider, try_generate


class Answer(BaseModel):
    value: float
    note: str


def ollama(handler):
    return OllamaProvider(base_url="http://ollama.test", model="qwen2.5:1.5b",
                          client=httpx.Client(transport=httpx.MockTransport(handler)))


# --- selection ---------------------------------------------------------------

@pytest.mark.parametrize("value, cls", [("claude", ClaudeProvider), ("anthropic", ClaudeProvider),
                                        ("OLLAMA", OllamaProvider), (" ollama ", OllamaProvider),
                                        ("gemini", GeminiProvider), ("Google", GeminiProvider)])
def test_provider_selected_by_env(monkeypatch, value, cls):
    monkeypatch.setenv("LLM_PROVIDER", value)
    assert isinstance(get_provider(), cls)


def test_default_is_claude(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setattr(llm.settings, "llm_provider", "claude")
    assert get_provider().name == "claude"


def test_unknown_provider_is_a_clear_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mistral")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER 'mistral'"):
        get_provider()


# --- Ollama ------------------------------------------------------------------

def test_ollama_request_body_and_reply():
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "مرحبا"}})

    out = ollama(handler).generate("نظام", "سؤال", max_tokens=50, temperature=0.2)
    assert out == "مرحبا"
    assert seen["url"] == "http://ollama.test/api/chat"
    b = seen["body"]
    assert b["model"] == "qwen2.5:1.5b" and b["stream"] is False
    assert b["messages"] == [{"role": "system", "content": "نظام"}, {"role": "user", "content": "سؤال"}]
    assert b["options"] == {"temperature": 0.2, "num_predict": 50}
    assert "format" not in b


def test_ollama_structured_sends_schema_and_images_and_parses():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"message": {"content": '{"value": 60, "note": "حد أقصى"}'}})

    out = ollama(handler).generate_structured("s", "p", Answer, images=[b"png"])
    assert out == Answer(value=60, note="حد أقصى")
    assert seen["body"]["format"] == Answer.model_json_schema()
    assert seen["body"]["messages"][1]["images"] == ["cG5n"]  # base64 of b"png"


def test_ollama_structured_bad_json_returns_none():
    out = ollama(lambda r: httpx.Response(200, json={"message": {"content": "not json"}})) \
        .generate_structured("s", "p", Answer)
    assert out is None


def test_ollama_down_is_unavailable():
    def handler(req):
        raise httpx.ConnectError("refused", request=req)

    p = ollama(handler)
    assert p.is_available() is False
    with pytest.raises(LLMUnavailable):
        p.generate("s", "p")


def test_ollama_up_is_available():
    assert ollama(lambda r: httpx.Response(200, json={"models": []})).is_available() is True


# --- Claude ------------------------------------------------------------------

def fake_anthropic(calls, **creds):
    class Messages:
        def create(self, **kw):
            calls.update(kw)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="شرح")])

        def parse(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="refusal", parsed_output=None)

    return SimpleNamespace(messages=Messages(), api_key=creds.get("api_key"),
                           auth_token=None, credentials=None)


def test_claude_generate_uses_configured_model():
    calls = {}
    p = ClaudeProvider(model="claude-opus-5-5", client=fake_anthropic(calls, api_key="k"))
    assert p.generate("s", "p", max_tokens=10) == "شرح"
    assert calls["model"] == "claude-opus-5-5" and calls["system"] == "s" and calls["max_tokens"] == 10


def test_claude_refusal_gives_none():
    assert ClaudeProvider(client=fake_anthropic({}, api_key="k")).generate_structured("s", "p", Answer) is None


def test_claude_without_credentials_is_unavailable():
    assert ClaudeProvider(client=fake_anthropic({})).is_available() is False
    assert ClaudeProvider(client=fake_anthropic({}, api_key="k")).is_available() is True


# --- graceful degradation ----------------------------------------------------

def test_try_generate_returns_none_when_provider_is_down(monkeypatch):
    class Down:
        name = "down"
        def is_available(self): return False
        def generate(self, *a, **k): raise AssertionError("must not be called")

    monkeypatch.setattr(llm, "get_provider", lambda name=None: Down())
    assert try_generate("s", "p") is None


def test_llm_extractor_refuses_clearly_when_unavailable(monkeypatch, tmp_path):
    from app.ingest import extract_llm

    class Down:
        name = "ollama"
        def is_available(self): return False

    monkeypatch.setattr(extract_llm, "get_provider", lambda: Down())
    with pytest.raises(LLMUnavailable, match="--method rules"):
        extract_llm.extract_pdf(tmp_path / "x.pdf")


# --- /api/health ---------------------------------------------------------------

def test_health_reports_provider_without_calling_it(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main

    class NoKey:
        name = "claude"
        def is_available(self): return False
        def generate(self, *a, **k): raise AssertionError("health must not call the model")

    monkeypatch.setattr(main, "get_provider", lambda: NoKey())
    client = TestClient(main.app)
    for path in ("/api/health", "/health"):
        assert client.get(path).json() == {"status": "ok", "llm_provider": "claude", "llm_available": False,
                                           "offline": False}


def test_health_pings_ollama_with_short_timeout(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as main

    seen = {}

    class Ollama:
        name = "ollama"
        def is_available(self, timeout=3):
            seen["timeout"] = timeout
            return True

    monkeypatch.setattr(main, "get_provider", lambda: Ollama())
    r = TestClient(main.app).get("/api/health").json()
    assert r["llm_provider"] == "ollama" and r["llm_available"] is True and seen["timeout"] == 1


# --- Gemini (google-genai client faked) ---------------------------------------

class FakeModels:
    def __init__(self, text="", error=None):
        self.text, self.error, self.calls = text, error, []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.text)


def gemini(text="", error=None):
    models = FakeModels(text, error)
    return GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models)), models


def test_gemini_generate_sends_system_and_limits_without_temperature():
    p, models = gemini("شرح قصير")
    assert p.generate("نظام", "سؤال", max_tokens=200, temperature=0.7) == "شرح قصير"
    call = models.calls[0]
    assert call["model"] == "gemini-3.8-flash" and call["contents"] == "سؤال"
    assert call["config"].system_instruction == "نظام" and call["config"].max_output_tokens == 200
    assert call["config"].temperature is None  # Gemini 3.6+ ignores it


def test_gemini_structured_parses_json_and_rejects_bad_output():
    p, models = gemini(json.dumps({"value": 3, "note": "ص22"}))
    assert p.generate_structured("s", "p", Answer) == Answer(value=3, note="ص22")
    assert models.calls[0]["config"].response_mime_type == "application/json"
    p, _ = gemini("ليس JSON")
    assert p.generate_structured("s", "p", Answer) is None


def test_gemini_errors_become_unavailable():
    p, _ = gemini(error=TimeoutError("slow"))
    with pytest.raises(LLMUnavailable):
        p.generate("s", "p")


def test_gemini_without_key_is_unavailable(monkeypatch):
    monkeypatch.setattr(llm.settings, "gemini_api_key", None)
    p = GeminiProvider()
    assert not p.is_available()
    with pytest.raises(LLMUnavailable):
        p.generate("s", "p")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert try_generate("s", "p") is None
