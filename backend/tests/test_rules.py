"""Rule engine and compliance: verdicts, conflicts, setbacks, project input, native numbers."""
from app.core.schemas import Citation, GuideScope, Requirement, Verdict
from app.rules.engine import classify
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.core.schemas import Citation, Guide, GuideScope, ProjectInput, ProjectType, Requirement
from app.main import app
from app.rules.compliance import check
from app.agent.graph import build_graph
from app.api.envelope_route import build_envelopes
from app.core.schemas import AnalyzeRequest
from pydantic import ValidationError
from app.core.schemas import ProjectInput, ProjectType
import numpy as np
from app.core.native import to_native


# ----------------------------------------------------------------------
# From test_rules.py
# ----------------------------------------------------------------------

def req(metric, value, guide="G1", op=None, scope=GuideScope.general, ambiguous=False):
    return Requirement(metric=metric, value=value, operator=op, scope=scope, ambiguous=ambiguous,
                       citation=Citation(guide_id=guide, guide_name=guide, article="5", page=3))


def one(*reqs):
    [f] = classify(list(reqs))
    return f


def test_same_value_is_consistent():
    f = one(req("floors", 4), req("floors", 4, "G2"))
    assert f.verdict == Verdict.consistent and f.governing_value == 4


def test_stricter_max_applies():
    f = one(req("height_m", 16), req("height_m", 12, "G2"))
    assert f.verdict == Verdict.consistent
    assert f.governing_value == 12 and f.governing_citation.guide_id == "G2"


def test_stricter_min_applies_for_setbacks():
    f = one(req("setback_front_m", 2), req("setback_front_m", 5, "G2"))
    assert f.verdict == Verdict.consistent and f.governing_value == 5


def test_special_stricter_than_general_is_consistent():
    f = one(req("floors", 4), req("floors", 2, "WADI", scope=GuideScope.special))
    assert f.verdict == Verdict.consistent and f.governing_value == 2


def test_special_more_permissive_needs_interpretation():
    f = one(req("floors", 4), req("floors", 6, "WADI", scope=GuideScope.special))
    assert f.verdict == Verdict.needs_interpretation
    assert f.governing_value == 4  # stricter shown as advisory


def test_lower_above_upper_is_conflict():
    f = one(req("floors", 3, op=">="), req("floors", 2, "G2", op="<="))
    assert f.verdict == Verdict.conflicting


def test_different_exact_values_conflict():
    f = one(req("parking_per_unit", 1, op="="), req("parking_per_unit", 2, "G2", op="="))
    assert f.verdict == Verdict.conflicting


def test_compatible_range():
    f = one(req("floors", 2, op=">="), req("floors", 4, "G2", op="<="))
    assert f.verdict == Verdict.consistent and (f.allowed_min, f.allowed_max) == (2, 4)


def test_missing_or_ambiguous_needs_interpretation():
    assert one(req("floors", None), req("floors", 4, "G2")).verdict == Verdict.needs_interpretation
    assert one(req("floors", 4, ambiguous=True)).verdict == Verdict.needs_interpretation


# ----------------------------------------------------------------------
# From test_compliance.py
# Project compliance check: pure function (rules/compliance.py) and POST /api/check.
#
# Real values come from the verified requirement tables in data/guides/requirements/.
# No language model takes part: every verdict and audit sentence is deterministic.
# ----------------------------------------------------------------------

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]


def square(lon, lat, d=0.0006):  # ~61 m x ~67 m, about 4,030 m²
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


OUTSIDE_WADI = square(46.70, 24.80)  # city-wide guides only
INSIDE_T52 = square(46.605, 24.695)  # wholly inside the (approximate) T5.2 zone
ON_T41_T52 = square(46.5898, 24.7198, d=0.0004)  # across the corner where T4.1 and T5.2 meet


def project(**kw):
    base = {"land_use": "residential", "building_height_m": 12, "floors": 3,
            "setbacks_m": {"front": 6, "side": 3, "rear": 3}, "built_footprint_m2": 1500,
            "units_count": 12, "parking_spaces": 18}
    setbacks = kw.pop("setbacks", {})
    base["setbacks_m"] = {**base["setbacks_m"], **setbacks}
    return {**base, **kw}


def run(geom, proj=None, **conditions):
    r = client.post("/api/check", json={"parcel_geometry": geom, "project": proj or project(), "conditions": conditions})
    assert r.status_code == 200, r.text
    return r.json()


def by_metric(body):
    return {x["metric"]: x for x in body["results"]}


def ids(result):
    return {s["guide_id"] for s in result["sources"]}


# --- through the endpoint, with real guide values ---------------------------------------------

def test_compliant_project_city_wide_guide():
    b = run(OUTSIDE_WADI, street_width_m=20)
    m = by_metric(b)
    for k in ("setback_front_m", "setback_side_m", "setback_rear_m", "coverage_ratio", "parking_per_unit"):
        assert m[k]["status"] == "compliant", (k, m[k]["audit"])
    cov = m["coverage_ratio"]
    assert cov["limit"] == 65 and cov["operator"] == "<=" and 0 < cov["margin"] < 65
    [s] = cov["sources"]
    assert (s["guide_id"], s["page"], s["article"]) == ("MOMAH-RES-2024", 22, "البند 2-4 فقرة 1")
    assert s["version"] and s["issuing_authority"] and s["url"].startswith("https://")
    assert m["setback_front_m"]["limit"] == 4  # one fifth of a 20 m street, at least 3 m
    assert b["disclaimer"] == "تقرير استرشادي وليس قرارًا رسميًا. لا يحسم التعارض بين الأدلة بل يحيله للجهة المختصة، ولا تُحفظ أي بيانات."
    assert b["summary"]["total"] == len(b["results"])
    assert {x["metric"] for x in b["not_covered"]} == {"floors", "far"}  # no guide sets them for a block of flats
    assert m["height_m"]["limit"] == 23


def test_coverage_conflict():
    b = run(OUTSIDE_WADI, project(built_footprint_m2=2900), street_width_m=20)  # ~72 % of the parcel
    cov = by_metric(b)["coverage_ratio"]
    assert cov["status"] == "conflict" and cov["status_ar"] == "متعارض"
    assert cov["margin"] < 0 and "تخالف" in cov["audit"] and "ص21" in cov["audit"]


def test_setback_conflict():
    side = by_metric(run(OUTSIDE_WADI, project(setbacks={"side": 1}), street_width_m=20))["setback_side_m"]
    assert side["status"] == "conflict" and side["margin"] == -1 and side["limit"] == 2


def test_missing_project_input_is_uncertain():
    g = by_metric(run(OUTSIDE_WADI, street_width_m=20))["ground_floor_level_m"]
    assert g["status"] == "uncertain" and g["project_value"] is None
    assert "غير متوفر في بيانات المشروع" in g["audit"]


def test_condition_not_given_is_uncertain():
    f = by_metric(run(OUTSIDE_WADI))["setback_front_m"]  # street width not given
    assert f["status"] == "uncertain" and "عرض الشارع" in f["audit"] and "يُحال للجهة المختصة" in f["audit"]


def test_two_guides_disagree_reports_both_and_picks_neither():
    # C1b: on a 40 m street the ministry guide asks 8 m, the Wadi Hanifa code 6 m. The project gives 7 m.
    f = by_metric(run(INSIDE_T52, project(setbacks={"front": 7}), street_width_m=40))["setback_front_m"]
    assert f["status"] == "uncertain"
    assert ids(f) == {"MOMAH-RES-2024", "RCRC-WH-T5.2-2024"}
    assert {(s["guide_id"], s["value"], s["passes"]) for s in f["sources"]} == {
        ("MOMAH-RES-2024", 8, False), ("RCRC-WH-T5.2-2024", 6, True)}
    assert "تختلف في الحد" in f["audit"] and "يُحال للجهة المختصة" in f["audit"]


def test_breaking_a_zone_guide_with_approximate_boundary_is_uncertain():
    fl = by_metric(run(INSIDE_T52))["floors"]  # T5.2 allows 2 floors, the project has 3
    assert fl["status"] == "uncertain" and fl["margin"] == -1
    [s] = fl["sources"]
    assert s["applies_certainly"] is False and "تقريبية" in s["applicability_note"]


def test_breaking_city_wide_and_zone_guide_is_conflict():
    # 1 m side setback: below 2 m in the ministry guide (applies city-wide) and in T5.2 (approximate zone)
    side = by_metric(run(INSIDE_T52, project(setbacks={"side": 1})))["setback_side_m"]
    assert side["status"] == "conflict" and ids(side) == {"MOMAH-RES-2024", "RCRC-WH-T5.2-2024"}


def test_boundary_parcel_is_uncertain():
    b = run(ON_T41_T52, project(built_footprint_m2=500))
    assert b["parcel_info"]["on_boundary"] is True
    fl = by_metric(b)["floors"]
    assert fl["status"] == "uncertain" and "على حدود" in fl["sources"][0]["applicability_note"]


def test_newer_unextracted_version_is_named(newest_t52_not_extracted):
    assert any("RCRC-WH-T5.2-2024" in n for n in run(INSIDE_T52)["notes"])


def test_commercial_project_gets_no_residential_guide():
    b = run(OUTSIDE_WADI, project(land_use="commercial"))
    assert b["results"] == [] and b["guides"] == []


@pytest.mark.parametrize("geom, code", [(square(39.2, 21.5), 422), ({"type": "Point", "coordinates": [46.7, 24.7]}, 422)])
def test_invalid_parcel(geom, code):
    r = client.post("/api/check", json={"parcel_geometry": geom, "project": project()})
    assert r.status_code == code and isinstance(r.json()["detail"], str)


def test_invalid_project_rejected():
    r = client.post("/api/check", json={"parcel_geometry": OUTSIDE_WADI, "project": project(floors=0)})
    assert r.status_code == 422


# --- the known conflict cases (backend/eval/conflict_cases.jsonl) -------------------------------------

CASES = [json.loads(line) for line in (ROOT / "backend/eval/conflict_cases.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


# a project value that meets the more permissive guide but not the stricter one
BETWEEN = {"C1b": project(setbacks={"front": 7}),            # 8 m (ministry) vs 6 m (code)
           "C2b": project(built_footprint_m2=2800),           # ~69 %: 65 % (ministry) vs 75 % (code, courtyard)
           "C3a": project(parking_spaces=15)}                 # 1.25 per unit: 1.5 (ministry) vs 1 (code)


def _case_run(case, proj=None):
    rq = case["request"]
    cond = {k: rq[k] for k in ("has_courtyard", "unit_area_m2") if k in rq}
    cond["street_width_m"] = 40 if rq["parcel_id"] == "P-002" else 20
    return by_metric(run(INSIDE_T52, proj, **cond))[case["metric"]]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_known_conflict_cases_cite_both_guides(case):
    res = _case_run(case)
    pages = {(s["guide_id"], s["page"]) for s in res["sources"]}
    for gid, page in case["expected_citations"]:
        assert (gid, page) in pages, (case["id"], pages)


@pytest.mark.parametrize("cid", sorted(BETWEEN))
def test_known_disagreements_are_referred_when_the_project_falls_between(cid):
    case = next(c for c in CASES if c["id"] == cid)
    res = _case_run(case, BETWEEN[cid])
    assert res["status"] == "uncertain", (cid, res["audit"])
    assert {s["passes"] for s in res["sources"] if s["value"] is not None} == {True, False}
    assert "يُحال للجهة المختصة" in res["audit"]


def test_c4_guides_that_cannot_be_met_together_are_flagged():
    g = by_metric(run(INSIDE_T52))["ground_floor_level_m"]
    assert g["status"] == "uncertain" and "لا يمكن تحقيقهما معاً" in g["audit"]


# --- the pure function ------------------------------------------------------------------------

def creq(metric, value, guide="G1", op=None, note=None):
    return Requirement(metric=metric, value=value, operator=op, note=note, version="1",
                       citation=Citation(guide_id=guide, guide_name=guide, article="م5", page=3))


def guide(gid, zone=None):
    return Guide(guide_id=gid, name=gid, version="1", issuing_authority="جهة", applies_to=list(ProjectType),
                 scope=GuideScope.special if zone else GuideScope.general, zone_ids=[zone] if zone else [])


INFO = {"area_m2": 1000, "zones": [{"zone_id": "Z1", "name": "نطاق", "overlap_pct": 100.0, "data_quality": "official"}]}
P = ProjectInput(**project(building_height_m=15, built_footprint_m2=600))


def test_pure_height_conflict_and_compliance():
    [h] = check(P, INFO, [creq("height_m", 12, op="<=")], [guide("G1")])
    assert (h.status, h.limit, h.margin) == ("conflict", 12, -3)
    [h] = check(P, INFO, [creq("height_m", 16, op="<=")], [guide("G1")])
    assert (h.status, h.margin) == ("compliant", 1)


def test_pure_official_zone_guides_disagree():
    reqs = [creq("height_m", 12, "G1", "<="), creq("height_m", 18, "G2", "<=")]
    [h] = check(P, INFO, reqs, [guide("G1"), guide("G2", "Z1")])
    assert h.status == "uncertain" and {s["guide_id"] for s in h.sources} == {"G1", "G2"}
    assert h.limit == 12  # the stricter value is shown, the verdict is still referred


def test_pure_missing_parcel_area_is_uncertain():
    [c] = check(P, {"zones": []}, [creq("coverage_ratio", 60, op="<=")], [guide("G1")])
    assert c.status == "uncertain" and "مساحة القطعة" in c.audit


def test_pure_conditional_record_is_uncertain():
    r = Requirement(metric="setback_front_m", value=None, ambiguous=True, note="يعتمد على مدخل غير متوفر: عرض الشارع",
                    citation=Citation(guide_id="G1", guide_name="G1", article="م5", page=3))
    [f] = check(P, INFO, [r], [guide("G1")])
    assert f.status == "uncertain" and "عرض الشارع" in f.audit


def test_pure_far_checked_only_when_a_guide_sets_it():
    assert [r.metric for r in check(P, INFO, [], [])] == []
    [f] = check(P, INFO, [creq("far", 1.5, op="<=")], [guide("G1")])
    assert f.metric == "far" and f.project_value == 1.8 and f.status == "conflict"


def test_pure_is_deterministic():
    reqs = [creq("height_m", 12, "G1", "<="), creq("setback_side_m", 2, "G1", ">=")]
    assert check(P, INFO, reqs, [guide("G1")]) == check(P, INFO, reqs, [guide("G1")])


# ----------------------------------------------------------------------
# From test_conflict_cases.py
# The four known cases between the Wadi Hanifa code (T5.2 v2.0) and the MoMAH residential guide,
# run end-to-end through the agent graph. Values verified against the PDF pages.
# ----------------------------------------------------------------------

CASES = [json.loads(l) for l in
         (Path(__file__).resolve().parents[1] / "eval/conflict_cases.jsonl").read_text(encoding="utf-8").splitlines()
         if l.strip()]
graph = build_graph()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    report = graph.invoke({"request": case["request"], "audit": []})["report"]
    f = next(f for f in report["findings"] if f["metric"] == case["metric"])
    assert f["verdict"] == case["expected_verdict"], f["reason"]
    if case.get("expected_governing") is not None:
        assert f["governing_value"] == pytest.approx(case["expected_governing"])
    cited = {(r["citation"]["guide_id"], r["citation"]["page"]) for r in f["requirements"]}
    assert set(map(tuple, case["expected_citations"])) <= cited


def test_report_quotes_precedence_clause_without_applying_it():
    report = graph.invoke({"request": {"parcel_id": "P-001", "project_type": "residential"}, "audit": []})["report"]
    clauses = {c["guide_id"]: c for c in report["precedence_clauses"]}  # the code's own, and the ministry's
    assert set(clauses) == {"RCRC-WH-T5.2-2024", "MOMAH-RES-2024"} and clauses["RCRC-WH-T5.2-2024"]["page"] == 3
    level = next(f for f in report["findings"] if f["metric"] == "ground_floor_level_m")
    assert level["verdict"] == "متعارض"  # still referred, not resolved by the clause


# ----------------------------------------------------------------------
# From test_side_setback_floors.py
# MoMAH residential guide, clause 2-4 item 4 (PDF p.22, printed p.21): the setback from neighbours is
# 2 m for buildings of five floors or fewer and 3 m for more than five floors. Side and rear both.
# ----------------------------------------------------------------------

client = TestClient(app)


def square(lon, lat, d=0.0006):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


OUTSIDE_WADI = square(46.70, 24.80)  # the ministry guide only


def side_check(floors, side, rear=None):
    proj = {"land_use": "residential", "building_height_m": 3.5 * floors, "floors": floors,
            "setbacks_m": {"front": 6, "side": side, "rear": side if rear is None else rear},
            "built_footprint_m2": 1500, "units_count": 12, "parking_spaces": 18}
    r = client.post("/api/check", json={"parcel_geometry": OUTSIDE_WADI, "project": proj, "conditions": {"street_width_m": 20}})
    assert r.status_code == 200, r.text
    return {x["metric"]: x for x in r.json()["results"]}


@pytest.mark.parametrize("metric", ["setback_side_m", "setback_rear_m"])
@pytest.mark.parametrize("floors, limit", [(5, 2), (6, 3)])
def test_limit_follows_floors(metric, floors, limit):
    res = side_check(floors, side=2.5)[metric]
    assert res["limit"] == limit
    [src] = res["sources"]
    assert (src["guide_id"], src["page"], src["article"]) == ("MOMAH-RES-2024", 22, "البند 2-4 فقرة 4")
    assert res["status"] == ("compliant" if limit == 2 else "conflict")


def test_unknown_floors_is_referred_in_the_guide_comparison():
    rep = build_graph().invoke({"request": {"parcel_geometry": OUTSIDE_WADI, "project_type": "residential"}, "audit": []})["report"]
    side = next(f for f in rep["findings"] if f["metric"] == "setback_side_m")
    assert side["verdict"] == "يحتاج تفسير من الجهة المختصة"
    assert "عدد أدوار المبنى" in side["requirements"][0]["note"]


def momah_envelope(floors):
    fc = build_envelopes(AnalyzeRequest(parcel_geometry=OUTSIDE_WADI, front_side="S", project_type="residential",
                                        street_width_m=20, floors=floors, building_type="apartment"))
    return next(f["properties"] for f in fc["features"] if f["properties"].get("guide_id") == "MOMAH-RES-2024")


@pytest.mark.parametrize("floors, side", [(5, 2), (6, 3)])
def test_envelope_uses_the_setback_for_the_floors(floors, side):
    p = momah_envelope(floors)
    assert p["values"]["setback_side_m"] == side and p["values"]["setback_rear_m"] == side


def test_envelope_without_floors_says_why_the_setback_is_missing():
    p = momah_envelope(None)
    assert "setback_side_m" not in p["values"]
    assert any("عدد أدوار المبنى" in n for n in p["notes"])
    assert p["footprint_area_m2"] > momah_envelope(5)["footprint_area_m2"]  # drawn without that setback


# ----------------------------------------------------------------------
# From test_project_input.py
# ----------------------------------------------------------------------

OK = {"land_use": "residential", "building_height_m": 12, "floors": 3,
      "setbacks_m": {"front": 6, "side": 2, "rear": 2}, "built_footprint_m2": 250,
      "units_count": 4, "parking_spaces": 6}


def make(**kw):
    return ProjectInput(**{**OK, **kw})


def errors(**kw) -> str:
    with pytest.raises(ValidationError) as e:
        make(**kw)
    return " | ".join(err["msg"] for err in e.value.errors())


def test_valid_project_and_default_total_area():
    p = make()
    assert p.land_use is ProjectType.residential
    assert p.total_floor_area_m2 == 750  # footprint x floors


def test_explicit_total_area_is_kept():
    assert make(total_floor_area_m2=800).total_floor_area_m2 == 800


@pytest.mark.parametrize("use", ["residential", "commercial", "mixed"])
def test_all_land_uses(use):
    assert make(land_use=use).land_use.value == use


def test_unknown_land_use_rejected():
    with pytest.raises(ValidationError):
        make(land_use="industrial")


@pytest.mark.parametrize("field, value, text", [
    ("building_height_m", 0, "ارتفاع المبنى يجب أن يكون أكبر من صفر"),
    ("building_height_m", 301, "ارتفاع المبنى لا يمكن أن يزيد على 300"),
    ("floors", 0, "عدد الأدوار يجب أن يكون أكبر من صفر"),
    ("floors", 81, "عدد الأدوار لا يمكن أن يزيد على 80"),
    ("built_footprint_m2", -5, "مساحة الدور الأرضي يجب أن يكون أكبر من صفر"),
    ("units_count", 0, "عدد الوحدات يجب أن يكون أكبر من صفر"),
    ("units_count", 2001, "عدد الوحدات لا يمكن أن يزيد على 2000"),
    ("parking_spaces", -1, "عدد المواقف يجب أن يكون صفراً أو أكثر"),
    ("parking_spaces", 10001, "عدد المواقف لا يمكن أن يزيد على 10000"),
])
def test_out_of_range_values_get_arabic_messages(field, value, text):
    assert text in errors(**{field: value})


def test_setbacks_allow_zero_but_not_negative_or_huge():
    assert make(setbacks_m={"front": 6, "side": 0, "rear": 0}).setbacks_m.side == 0
    assert "الارتداد الجانبي يجب أن يكون صفراً أو أكثر" in errors(setbacks_m={"front": 6, "side": -1, "rear": 2})
    assert "الارتداد الخلفي لا يمكن أن يزيد على 50" in errors(setbacks_m={"front": 6, "side": 2, "rear": 60})


def test_total_area_below_footprint_rejected():
    assert "لا يمكن أن يكون أقل من مساحة الدور الأرضي" in errors(total_floor_area_m2=100)


def test_fractional_floors_rejected():
    with pytest.raises(ValidationError):
        make(floors=2.5)


def test_parking_per_unit_and_zero_parking_allowed():
    assert make().parking_per_unit == 1.5
    assert make(parking_spaces=0).parking_per_unit == 0


def test_units_and_parking_are_required_whole_numbers():
    assert "units_count" in str(pytest.raises(ValidationError, ProjectInput, **{k: v for k, v in OK.items() if k != "units_count"}).value)
    with pytest.raises(ValidationError):
        make(units_count=1.5)


# ----------------------------------------------------------------------
# From test_native_numbers.py
# GeoPandas values reach the report as plain numbers: no "np.int32(40)" in the audit trail or the JSON.
# ----------------------------------------------------------------------

client = TestClient(app)


def test_to_native():
    v = to_native({"a": np.int32(40), "b": [np.float64(1.5), (np.bool_(True),)], "c": "x", "d": None})
    assert v == {"a": 40, "b": [1.5, (True,)], "c": "x", "d": None}
    assert type(v["a"]) is int and type(v["b"][0]) is float and type(v["b"][1][0]) is bool


@pytest.mark.parametrize("body", [{"parcel_id": "P-001", "project_type": "residential"},
                                  {"parcel_id": "P-002", "project_type": "residential"},
                                  {"parcel_id": "P-003", "project_type": "mixed"}])
def test_analyze_has_no_numpy_reprs(body):
    r = client.post("/api/analyze", json=body)
    assert r.status_code == 200, r.text
    text = json.dumps(r.json(), ensure_ascii=False)
    assert "np." not in text and "numpy" not in text
    audit = " ".join(map(str, r.json().get("audit_trail") or r.json().get("audit") or []))
    assert "np." not in audit
