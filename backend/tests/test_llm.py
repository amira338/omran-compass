"""Explanations by a language model: providers, usage, checks, offline mode, privacy of logs."""
import json
from types import SimpleNamespace
import httpx
import pytest
from pydantic import BaseModel
from app.llm import provider as llm
from app.llm import ClaudeProvider, GeminiProvider, LLMUnavailable, OllamaProvider, get_provider, try_generate
import re
from fastapi.testclient import TestClient
from app.agent import check_graph
from app.main import app
from app.report import explain as ex
from app.llm.provider import ClaudeProvider, GeminiProvider, OllamaProvider, _usage
from app.llm.usage import LRUCache, UsageMeter, meter
from app.core.config import settings
from app.llm import provider as prov
import logging
import app.main as app_main  # noqa: F401  installs the privacy log filter
from app.core.privacy import REDACTED, RedactQueryFilter, install, redact_path


# ----------------------------------------------------------------------
# From test_llm_provider.py
# The LLM layer, with no network: the Anthropic client and Ollama's HTTP are faked.
# ----------------------------------------------------------------------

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
                                           "offline": False, "started_at": main.STARTED_AT}


def test_health_says_when_the_code_was_loaded():
    """A server left running from before a change shows an old started_at (the cause of the
    'HTTP 500' of Dec 16-17: a stale or stopped backend), so start.ps1 and a person can tell."""
    from datetime import datetime
    from fastapi.testclient import TestClient
    import app.main as main

    started = TestClient(main.app).get("/api/health").json()["started_at"]
    assert abs((datetime.now() - datetime.fromisoformat(started)).total_seconds()) < 24 * 3600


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


@pytest.fixture(autouse=True)
def no_busy_memory():
    """GeminiProvider remembers a busy model across instances; every test starts without that memory."""
    GeminiProvider._busy_until.clear()
    yield
    GeminiProvider._busy_until.clear()


class GoogleError(Exception):
    """Stands in for google.genai.errors.APIError: it carries the HTTP status as `code`."""
    def __init__(self, code):
        super().__init__(f"{code}")
        self.code = code


class BusyThenOk:
    """The first model is overloaded (503), any other answers."""
    def __init__(self, busy="gemini-3.8-flash", code=503):
        self.busy, self.code, self.calls = busy, code, []

    def generate_content(self, *, model, contents, config):
        self.calls.append(model)
        if model == self.busy:
            raise GoogleError(self.code)
        return SimpleNamespace(text=json.dumps({"value": 1, "note": "ok"}), usage_metadata=None)


def test_gemini_overloaded_model_falls_back_once_and_says_which_answered():
    """Dec 17: gemini-3.8-flash answered 503 «high demand» / 504 for every call while 3.1-flash-lite answered."""
    from app.llm.usage import meter, metered_structured
    for code in (429, 503, 504):
        GeminiProvider._busy_until.clear()
        models = BusyThenOk(code=code)
        p = GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models),
                           fallback_model="gemini-3.1-flash-lite")
        assert metered_structured(p, "explain", "s", "p", Answer) == Answer(value=1, note="ok")
        assert models.calls == ["gemini-3.8-flash", "gemini-3.1-flash-lite"] and p.last_model == "gemini-3.1-flash-lite"
        assert meter.summary(last=1)["last"][-1]["model"] == "gemini-3.1-flash-lite"


def test_gemini_after_a_busy_answer_goes_to_the_fallback_first(monkeypatch):
    """Ami's run, Dec 17: the main model was busy, so each check waited ~20 s for its 503/504 before the
    lite model answered, close to the explanation time limit. After one busy answer the next calls skip it."""
    clock = [1000.0]
    monkeypatch.setattr(prov.time, "monotonic", lambda: clock[0])
    models = BusyThenOk()
    mk = lambda: GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models),
                                fallback_model="gemini-3.1-flash-lite")
    mk().generate("s", "p")
    assert models.calls == ["gemini-3.8-flash", "gemini-3.1-flash-lite"]
    models.calls.clear()
    mk().generate("s", "p")  # a new instance (every request makes one) remembers it too
    assert models.calls == ["gemini-3.1-flash-lite"]
    models.calls.clear()
    clock[0] += GeminiProvider.BUSY_FOR_S + 1  # after the pause the main model is tried first again
    models.busy = None
    mk().generate("s", "p")
    assert models.calls == ["gemini-3.8-flash"] and not GeminiProvider._busy_until


def test_gemini_busy_fallback_still_tries_the_main_model():
    models = BusyThenOk(busy="gemini-3.1-flash-lite")  # the lite model is the busy one now
    GeminiProvider._busy_until["gemini-3.8-flash"] = prov.time.monotonic() + 600
    p = GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models),
                       fallback_model="gemini-3.1-flash-lite")
    p.generate("s", "p")
    assert models.calls == ["gemini-3.1-flash-lite", "gemini-3.8-flash"] and p.last_model == "gemini-3.8-flash"


def test_gemini_does_not_retry_a_bad_key_or_without_fallback():
    models = BusyThenOk(code=403)  # bad key / no permission: another model would fail the same way
    p = GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models),
                       fallback_model="gemini-3.1-flash-lite")
    with pytest.raises(LLMUnavailable):
        p.generate("s", "p")
    assert models.calls == ["gemini-3.8-flash"]
    models = BusyThenOk()
    p = GeminiProvider(model="gemini-3.8-flash", api_key="test", client=SimpleNamespace(models=models), fallback_model=None)
    with pytest.raises(LLMUnavailable, match="503"):
        p.generate("s", "p")
    assert models.calls == ["gemini-3.8-flash"]


def test_gemini_without_key_is_unavailable(monkeypatch):
    monkeypatch.setattr(llm.settings, "gemini_api_key", None)
    p = GeminiProvider()
    assert not p.is_available()
    with pytest.raises(LLMUnavailable):
        p.generate("s", "p")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert try_generate("s", "p") is None


# ----------------------------------------------------------------------
# From test_explain.py
# Phase 7: the analysis graph and its explanations. No network and no model: providers are fakes.
# ----------------------------------------------------------------------

client = TestClient(app)


def square(lon, lat, d=0.0006):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


OUTSIDE_WADI = square(46.70, 24.80)
INSIDE_T52 = square(46.605, 24.695)


def project(**kw):
    base = {"land_use": "residential", "building_height_m": 12, "floors": 3,
            "setbacks_m": {"front": 6, "side": 3, "rear": 3}, "built_footprint_m2": 1500,
            "units_count": 12, "parking_spaces": 18}
    base["setbacks_m"] = {**base["setbacks_m"], **kw.pop("setbacks", {})}
    return {**base, **kw}


class FakeProvider:
    """Answers with whatever `write(facts)` returns per metric, and records every prompt."""
    name = "fake"

    def __init__(self, write=None, error=None, available=True):
        self.write, self.error, self.available, self.prompts = write, error, available, []

    def is_available(self):
        return self.available

    def generate_structured(self, system, prompt, schema, **kw):
        self.prompts.append(system + "\n" + prompt)
        if self.error:
            raise self.error
        facts = json.loads(prompt.split("\n", 1)[1])
        return schema(items=[{"metric": f["metric"], "text": self.write(f)} for f in facts])


@pytest.fixture
def provider(monkeypatch):
    holder = {}

    def use(p):
        holder["p"] = p
        monkeypatch.setattr("app.llm.get_provider", lambda name=None: p)
        return p
    return use


def run(geom, proj=None, llm=True, **conditions):
    r = client.post("/api/check", params={"explain": "true", "llm": str(llm).lower()},
                    json={"parcel_geometry": geom, "project": proj or project(), "conditions": conditions})
    assert r.status_code == 200, r.text
    return r.json()


def by_metric(b):
    return {x["metric"]: x for x in b["results"]}


# --- the graph -----------------------------------------------------------------------------

def test_graph_runs_every_node_in_order(provider):
    provider(FakeProvider(available=False))
    b = run(OUTSIDE_WADI, street_width_m=20)
    assert [t["node"] for t in b["trail"]] == check_graph.NODES
    assert "قوالب" in b["trail"][4]["detail"]


def test_graph_gives_the_same_verdicts_as_the_plain_check(provider):
    provider(FakeProvider(available=False))
    proj = project(built_footprint_m2=2900, setbacks={"side": 1})
    body = {"parcel_geometry": OUTSIDE_WADI, "project": proj, "conditions": {"street_width_m": 20}}
    plain = client.post("/api/check", json=body).json()
    graph = run(OUTSIDE_WADI, proj, street_width_m=20)
    assert [(r["metric"], r["status"], r["audit"]) for r in plain["results"]] == \
           [(r["metric"], r["status"], r["audit"]) for r in graph["results"]]
    assert plain["summary"] == graph["summary"]
    assert "explanation" not in plain["results"][0]  # the plain check stays as it was


def test_assemble_refuses_a_changed_verdict():
    s = {"results": [{"metric": "floors", "status": "compliant"}], "statuses": {"floors": "conflict"},
         "explanations": {}, "trail": []}
    with pytest.raises(RuntimeError, match="verdict changed"):
        check_graph.assemble(s)


# --- templates -----------------------------------------------------------------------------

def test_templates_for_all_three_statuses(provider):
    provider(FakeProvider(available=False))
    m = by_metric(run(INSIDE_T52, project(floors=3, built_footprint_m2=2900, setbacks={"side": 1})))
    m2 = by_metric(run(OUTSIDE_WADI, project(setbacks={"side": 1}), street_width_m=20))
    seen = {}
    for r in list(m.values()) + list(m2.values()):
        e = r["explanation"]
        assert e["source"] == "template" and e["source_ar"] == "شرح من قالب"
        assert 2 <= len(re.findall(r"\.(?:\s|$)", e["text"])) <= 3 and len(e["text"]) <= 420  # 2-3 sentences
        seen.setdefault(r["status"], e["text"])
    assert set(seen) == {"compliant", "conflict", "uncertain"}
    assert "لا يلزم أي إجراء" in seen["compliant"]
    assert "بفارق" in seen["conflict"] and "عدّل" in seen["conflict"]
    assert "يُحال للجهة المختصة" in seen["uncertain"] or "أضف القيمة" in seen["uncertain"]


def test_template_for_missing_value():
    r = {"metric": "parking_per_unit", "label": "المواقف لكل وحدة", "unit": "", "project_value": None,
         "limit": 1.5, "operator": ">=", "margin": None, "status": "uncertain", "status_ar": "غير مؤكد",
         "sources": [{"guide_name": "دليل", "article": "البند 2-4", "page": 22, "printed_page": 21, "value": 1.5,
                      "operator": ">=", "issuing_authority": "وزارة البلديات والإسكان"}]}
    t = ex.template(r)
    assert "لم تُدخل قيمة" in t and "ص21" in t and "لا يقل عن 1.5" in t


# --- LLM explanations and their post-check -----------------------------------------------

def plain_text(f):
    v = f["project_value"]
    return f"يحدد {f['requirements'][0]['guide']} حدًا لهذا البند، وقيمة مشروعك {'غير مدخلة' if v is None else f'{v:g}'}."


def test_llm_explanation_used_when_it_passes_the_checks(provider):
    provider(FakeProvider(write=plain_text))
    b = run(OUTSIDE_WADI, street_width_m=20)
    e = by_metric(b)["setback_front_m"]["explanation"]
    assert e["source"] == "llm" and e["source_ar"] == "شرح آلي" and "قيمة مشروعك 6" in e["text"]
    assert "fake" in b["trail"][4]["detail"]


def test_llm_output_that_flips_a_verdict_is_rejected(provider):
    provider(FakeProvider(write=lambda f: "المشروع متوافق مع الاشتراط ولا توجد مشكلة."))
    m = by_metric(run(OUTSIDE_WADI, project(setbacks={"side": 1}), street_width_m=20))
    side = m["setback_side_m"]
    assert side["status"] == "conflict"  # the verdict never moves
    assert side["explanation"]["source"] == "template"
    assert m["setback_front_m"]["explanation"]["source"] == "llm"  # compliant: same words are fine there


def test_llm_output_with_invented_numbers_is_rejected():
    r = {"metric": "floors", "label": "عدد الأدوار", "unit": "دور", "project_value": 3, "limit": 2,
         "operator": "<=", "margin": -1, "status": "conflict", "status_ar": "متعارض", "sources": []}
    facts = ex.llm_facts(r, None)
    assert ex.check_llm_text("الحد دوران ومشروعك 3 أدوار بفارق 1.", r, facts) is None
    assert "أرقام" in ex.check_llm_text("الحد 4 أدوار ومشروعك 3.", r, facts)
    assert "أرقام" in ex.check_llm_text("الحد ٥ أدوار.", r, facts)  # Arabic-Indic digits too
    assert "يناقض" in ex.check_llm_text("مشروعك يستوفي الاشتراط.", r, facts)
    assert ex.check_llm_text("مشروعك لا يستوفي الاشتراط، عدّله ليحقق الحد.", r, facts) is None
    assert ex.check_llm_text("x" * 500, r, facts) == "أطول من المسموح"


PARKING = {"metric": "parking_per_unit", "label": "المواقف لكل وحدة", "unit": "موقف", "project_value": 1.33,
           "limit": 1.5, "operator": ">=", "margin": -0.17, "status": "conflict", "status_ar": "متعارض",
           "sources": [{"guide_name": "دليل الوزارة للمباني السكنية 2024", "article": "البند 2-4 فقرة 6", "page": 22,
                        "printed_page": 21, "value": 1.5, "operator": ">=", "applies_certainly": True,
                        "issuing_authority": "وزارة البلديات والإسكان"}]}


@pytest.mark.parametrize("text", [
    "يشترط الدليل 1.5 موقف لكل وحدة على الأقل، ومشروعك 1.33 فقط، أي أقل بـ 0.17.",
    "مشروعك فيه نحو 1.3 موقف لكل وحدة، أقل من الحد الأدنى 1.5.",  # rounded
    "لديك 8 مواقف لـ6 وحدات، والمطلوب 9 مواقف، فينقصك موقف 1.",  # the entries, the total, the shortfall
    "مشروعك أقل من المطلوب بنحو 11% (البند 2-4 فقرة 6، ص21).",  # the difference as a share of the limit
    "زد عدد المواقف حتى يحقق المشروع الحد الأدنى، أو لكي يستوفي الاشتراط راجع الوزارة.",  # advice, not a verdict
])
def test_parking_explanation_with_computed_numbers_is_accepted(text):
    """Ami's run, Dec 17: Gemini answered, but the parking card fell back to the template because the check
    refused numbers it computed correctly (8 spaces, 6 units, 9 needed, 1.3, 11%)."""
    facts = ex.llm_facts(PARKING, None, ex.project_inputs("parking_per_unit", {"parking_spaces": 8, "units_count": 6}))
    assert facts["project_inputs"] == {"parking_spaces": 8, "units_count": 6}
    assert ex.check_llm_text(text, PARKING, facts) is None


@pytest.mark.parametrize("text, why", [
    ("يشترط الدليل 1.75 موقف لكل وحدة، ومشروعك 1.33.", "أرقام"),  # an invented guide value
    ("يشترط الدليل 3 مواقف لكل وحدة.", "أرقام"),
    ("الحد الأدنى 1.25 موقف ومشروعك 1.33.", "أرقام"),
    ("لديك 8 مواقف والمطلوب 12 موقفًا.", "أرقام"),  # a wrong total
    ("مشروعك يحقق الحد الأدنى للمواقف.", "يناقض"),  # states the opposite verdict
    ("المشروع مطابق للاشتراط.", "يناقض"),
])
def test_parking_explanation_that_invents_or_flips_is_still_refused(text, why):
    facts = ex.llm_facts(PARKING, None, ex.project_inputs("parking_per_unit", {"parking_spaces": 8, "units_count": 6}))
    assert why in ex.check_llm_text(text, PARKING, facts)


def test_project_inputs_only_for_metrics_computed_from_them():
    assert ex.project_inputs("floors", {"parking_spaces": 8, "units_count": 6}) is None
    assert ex.project_inputs("parking_per_unit", None) is None
    assert "project_inputs" not in ex.llm_facts(PARKING, None, None)  # unchanged when there is nothing to add


def test_template_says_which_way_a_limit_is_missed():
    assert "أقل من الحد الأدنى بفارق 0.17" in ex.template(PARKING)
    over = {**PARKING, "metric": "floors", "label": "عدد الأدوار", "unit": "دور", "project_value": 4, "limit": 3,
            "operator": "<=", "margin": -1, "sources": [{**PARKING["sources"][0], "value": 3, "operator": "<="}]}
    assert "أعلى من الحد الأقصى بفارق 1" in ex.template(over)


def test_check_sends_the_parking_entries_to_the_explanation(provider):
    seen = []
    provider(FakeProvider(write=lambda f: seen.append(f) or plain_text(f)))
    run(OUTSIDE_WADI, project(units_count=6, parking_spaces=8), street_width_m=20)
    park = [f for f in seen if f["metric"] == "parking_per_unit"]
    assert park and park[0]["project_inputs"] == {"parking_spaces": 8, "units_count": 6}
    assert all("project_inputs" not in f for f in seen if f["metric"] != "parking_per_unit")


@pytest.mark.parametrize("p", [FakeProvider(available=False), FakeProvider(error=TimeoutError("slow")),
                               FakeProvider(error=RuntimeError("quota"))])
def test_provider_unavailable_or_failing_falls_back_to_templates(provider, p):
    provider(p)
    b = run(OUTSIDE_WADI, street_width_m=20)
    assert {r["explanation"]["source"] for r in b["results"]} == {"template"}


def test_llm_timeout_falls_back():
    import threading
    import time
    release = threading.Event()

    class Slow(FakeProvider):
        def generate_structured(self, *a, **k):
            release.wait(5)
    r = {"metric": "floors", "label": "عدد الأدوار", "unit": "دور", "project_value": 3, "limit": 2, "operator": "<=",
         "margin": -1, "status": "conflict", "status_ar": "متعارض", "sources": []}
    out, audit = ex.explain([r], {}, Slow(), timeout_s=0.1)
    # let the abandoned call end now, so its usage record lands in this test and not in a later one
    release.set()
    time.sleep(0.2)
    assert out["floors"]["source"] == "template" and "تجاوز" in audit[0]


def test_llm_switch_off_uses_templates(provider):
    p = provider(FakeProvider(write=plain_text))
    b = run(OUTSIDE_WADI, llm=False, street_width_m=20)
    assert {r["explanation"]["source"] for r in b["results"]} == {"template"} and not p.prompts


def test_prompt_carries_nothing_about_the_parcel(provider):
    p = provider(FakeProvider(write=plain_text))
    b = run(INSIDE_T52)
    prompt = "\n".join(p.prompts)
    assert prompt
    for lon, lat in INSIDE_T52["coordinates"][0]:
        assert f"{lon}" not in prompt and f"{lat}" not in prompt
    for word in ("coordinates", "Polygon", "geometry", "zone", "area_m2", "district"):
        assert word not in prompt
    info = b["parcel_info"]
    assert f"{info['area_m2']}" not in prompt
    if info.get("district"):
        assert info["district"]["name"] not in prompt


# ----------------------------------------------------------------------
# From test_llm_usage.py
# AI FinOps: every LLM call is counted (tokens, latency, cache) in memory, never its content;
# identical explanation requests are served from the cache without a new call.
# ----------------------------------------------------------------------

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


# ----------------------------------------------------------------------
# From test_offline.py
# OFFLINE=true: no request leaves the machine. Cloud LLMs are refused (templates instead),
# Ollama only on this machine, the embedder reads the local cache only, /api/health tells the frontend.
# ----------------------------------------------------------------------

client = TestClient(app)


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "offline", True)
    monkeypatch.setattr(settings, "gemini_api_key", "test-not-a-real-key")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)


@pytest.mark.parametrize("name", ["claude", "gemini", "google", "anthropic"])
def test_cloud_providers_are_refused(offline, name):
    p = prov.get_provider(name)
    assert isinstance(p, prov.OfflineBlocked) and not p.is_available()
    with pytest.raises(prov.LLMUnavailable):
        p.generate_structured("s", "p", object)


def test_ollama_only_on_this_machine(offline, monkeypatch):
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:11434")
    assert isinstance(prov.get_provider("ollama"), prov.OllamaProvider)
    monkeypatch.setattr(settings, "ollama_base_url", "http://gpu-box.example.com:11434")
    assert isinstance(prov.get_provider("ollama"), prov.OfflineBlocked)


def test_online_mode_is_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "offline", False)
    monkeypatch.setattr(settings, "gemini_api_key", "test-not-a-real-key")
    assert isinstance(prov.get_provider("gemini"), prov.GeminiProvider)


def test_health_reports_offline(offline, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    b = client.get("/api/health").json()
    assert b["offline"] is True and b["llm_available"] is False


def test_check_explains_with_templates_when_offline(offline, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    b = run(OUTSIDE_WADI, street_width_m=20)
    assert {r["explanation"]["source"] for r in b["results"]} == {"template"}


def test_embedder_reads_the_local_cache_only(offline, monkeypatch):
    calls = []

    def fake_download(repo, filename, **kw):
        calls.append(kw)
        raise FileNotFoundError("stop here")
    import huggingface_hub
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_download)
    from app.rag.embedder import OnnxEmbedder
    with pytest.raises(FileNotFoundError):
        OnnxEmbedder("m", "onnx/model.onnx", "tok.model")
    assert calls and calls[0].get("local_files_only") is True


# ----------------------------------------------------------------------
# From test_privacy_logging.py
# The access log never shows query strings (search text) unless LOG_QUERIES=true.
# ----------------------------------------------------------------------

def _access_record(path):
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                             ("127.0.0.1:5000", "GET", path, "1.1", 200), None)


def test_redact_path():
    assert redact_path("/api/search?q=%D8%A7%D8%B1%D8%AA%D8%AF%D8%A7%D8%AF&k=8") == "/api/search" + REDACTED
    assert redact_path("/api/health") == "/api/health"


def test_filter_rewrites_the_access_line():
    rec = _access_record("/api/sources/quote?guide=X&page=3&q=secret")
    assert RedactQueryFilter().filter(rec)
    msg = rec.getMessage()
    assert "secret" not in msg and "/api/sources/quote" + REDACTED in msg and "200" in msg


def test_installed_on_uvicorn_access_by_default(caplog):
    logger = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, RedactQueryFilter) for f in logger.filters)
    install(False)  # idempotent
    assert sum(isinstance(f, RedactQueryFilter) for f in logger.filters) == 1
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        logger.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:1", "GET", "/api/search?q=private words", "1.1", 200)
    assert "private words" not in caplog.text and REDACTED in caplog.text


def test_no_request_bodies_are_logged(caplog):
    from fastapi.testclient import TestClient
    client = TestClient(app_main.app)
    with caplog.at_level(logging.DEBUG):
        client.post("/api/check", json={"parcel_id": "P-002", "project_type": "residential",
                                        "proposed": {"height_m": 8, "floors": 2}})
    assert "P-002" not in caplog.text and "height_m" not in caplog.text
