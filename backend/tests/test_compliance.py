"""Project compliance check: pure function (rules/compliance.py) and POST /api/check.

Real values come from the verified requirement tables in data/guides/requirements/.
No language model takes part: every verdict and audit sentence is deterministic.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.schemas import Citation, Guide, GuideScope, ProjectInput, ProjectType, Requirement
from app.main import app
from app.rules.compliance import check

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
    assert {x["metric"] for x in b["not_covered"]} >= {"height_m", "far"}  # no guide sets them yet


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
    assert ids(f) == {"MOMAH-RES-2024", "RCRC-T5.2-v2.0"}
    assert {(s["guide_id"], s["value"], s["passes"]) for s in f["sources"]} == {
        ("MOMAH-RES-2024", 8, False), ("RCRC-T5.2-v2.0", 6, True)}
    assert "تختلف في الحد" in f["audit"] and "يُحال للجهة المختصة" in f["audit"]


def test_breaking_a_zone_guide_with_approximate_boundary_is_uncertain():
    fl = by_metric(run(INSIDE_T52))["floors"]  # T5.2 allows 2 floors, the project has 3
    assert fl["status"] == "uncertain" and fl["margin"] == -1
    [s] = fl["sources"]
    assert s["applies_certainly"] is False and "تقريبية" in s["applicability_note"]


def test_breaking_city_wide_and_zone_guide_is_conflict():
    # 1 m side setback: below 2 m in the ministry guide (applies city-wide) and in T5.2 (approximate zone)
    side = by_metric(run(INSIDE_T52, project(setbacks={"side": 1})))["setback_side_m"]
    assert side["status"] == "conflict" and ids(side) == {"MOMAH-RES-2024", "RCRC-T5.2-v2.0"}


def test_boundary_parcel_is_uncertain():
    b = run(ON_T41_T52, project(built_footprint_m2=500))
    assert b["parcel_info"]["on_boundary"] is True
    fl = by_metric(b)["floors"]
    assert fl["status"] == "uncertain" and "على حدود" in fl["sources"][0]["applicability_note"]


def test_newer_unextracted_version_is_named():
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


# --- the known conflict cases (eval/conflict_cases.jsonl) -------------------------------------

CASES = [json.loads(line) for line in (ROOT / "eval/conflict_cases.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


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

def req(metric, value, guide="G1", op=None, note=None):
    return Requirement(metric=metric, value=value, operator=op, note=note, version="1",
                       citation=Citation(guide_id=guide, guide_name=guide, article="م5", page=3))


def guide(gid, zone=None):
    return Guide(guide_id=gid, name=gid, version="1", issuing_authority="جهة", applies_to=list(ProjectType),
                 scope=GuideScope.special if zone else GuideScope.general, zone_ids=[zone] if zone else [])


INFO = {"area_m2": 1000, "zones": [{"zone_id": "Z1", "name": "نطاق", "overlap_pct": 100.0, "data_quality": "official"}]}
P = ProjectInput(**project(building_height_m=15, built_footprint_m2=600))


def test_pure_height_conflict_and_compliance():
    [h] = check(P, INFO, [req("height_m", 12, op="<=")], [guide("G1")])
    assert (h.status, h.limit, h.margin) == ("conflict", 12, -3)
    [h] = check(P, INFO, [req("height_m", 16, op="<=")], [guide("G1")])
    assert (h.status, h.margin) == ("compliant", 1)


def test_pure_official_zone_guides_disagree():
    reqs = [req("height_m", 12, "G1", "<="), req("height_m", 18, "G2", "<=")]
    [h] = check(P, INFO, reqs, [guide("G1"), guide("G2", "Z1")])
    assert h.status == "uncertain" and {s["guide_id"] for s in h.sources} == {"G1", "G2"}
    assert h.limit == 12  # the stricter value is shown, the verdict is still referred


def test_pure_missing_parcel_area_is_uncertain():
    [c] = check(P, {"zones": []}, [req("coverage_ratio", 60, op="<=")], [guide("G1")])
    assert c.status == "uncertain" and "مساحة القطعة" in c.audit


def test_pure_conditional_record_is_uncertain():
    r = Requirement(metric="setback_front_m", value=None, ambiguous=True, note="يعتمد على مدخل غير متوفر: عرض الشارع",
                    citation=Citation(guide_id="G1", guide_name="G1", article="م5", page=3))
    [f] = check(P, INFO, [r], [guide("G1")])
    assert f.status == "uncertain" and "عرض الشارع" in f.audit


def test_pure_far_checked_only_when_a_guide_sets_it():
    assert [r.metric for r in check(P, INFO, [], [])] == []
    [f] = check(P, INFO, [req("far", 1.5, op="<=")], [guide("G1")])
    assert f.metric == "far" and f.project_value == 1.8 and f.status == "conflict"


def test_pure_is_deterministic():
    reqs = [req("height_m", 12, "G1", "<="), req("setback_side_m", 2, "G1", ">=")]
    assert check(P, INFO, reqs, [guide("G1")]) == check(P, INFO, reqs, [guide("G1")])
