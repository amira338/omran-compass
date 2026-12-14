"""Phase 7: the analysis graph and its explanations. No network and no model: providers are fakes."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app.agent import check_graph
from app.main import app
from app.report import explain as ex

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


@pytest.mark.parametrize("p", [FakeProvider(available=False), FakeProvider(error=TimeoutError("slow")),
                               FakeProvider(error=RuntimeError("quota"))])
def test_provider_unavailable_or_failing_falls_back_to_templates(provider, p):
    provider(p)
    b = run(OUTSIDE_WADI, street_width_m=20)
    assert {r["explanation"]["source"] for r in b["results"]} == {"template"}


def test_llm_timeout_falls_back():
    import time

    class Slow(FakeProvider):
        def generate_structured(self, *a, **k):
            time.sleep(1)
    r = {"metric": "floors", "label": "عدد الأدوار", "unit": "دور", "project_value": 3, "limit": 2, "operator": "<=",
         "margin": -1, "status": "conflict", "status_ar": "متعارض", "sources": []}
    out, audit = ex.explain([r], {}, Slow(), timeout_s=0.1)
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
