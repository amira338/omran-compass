"""Optional project facts (street width, unit area, ground-floor level, courtyard) and POST /api/whatif."""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.schemas import ProjectInput
from app.main import app
from app.rules.compliance import diff_summary

client = TestClient(app)


def square(lon, lat, d=0.0006):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


OUTSIDE_WADI = square(46.70, 24.80)
INSIDE_T52 = square(46.605, 24.695)


def project(**kw):
    base = {"land_use": "residential", "building_height_m": 12, "floors": 3,
            "setbacks_m": {"front": 6, "side": 3, "rear": 3}, "built_footprint_m2": 1500,
            "units_count": 12, "parking_spaces": 18}
    if "setbacks" in kw:
        base["setbacks_m"] = {**base["setbacks_m"], **kw.pop("setbacks")}
    return {**base, **kw}


def check(geom, proj):
    r = client.post("/api/check", json={"parcel_geometry": geom, "project": proj})
    assert r.status_code == 200, r.text
    return {x["metric"]: x for x in r.json()["results"]}


# --- new optional fields -----------------------------------------------------------------------

def test_new_fields_are_optional():
    p = ProjectInput(**project())
    assert (p.street_width_m, p.avg_unit_area_m2, p.ground_floor_level_m, p.has_courtyard) == (None, None, None, None)


@pytest.mark.parametrize("field, value, msg", [
    ("street_width_m", 0, "عرض الشارع يجب أن يكون أكبر من صفر"),
    ("street_width_m", 500, "عرض الشارع لا يمكن أن يزيد على 200"),
    ("avg_unit_area_m2", -5, "متوسط مساحة الوحدة يجب أن يكون أكبر من صفر"),
    ("ground_floor_level_m", -0.2, "منسوب الدور الأرضي يجب أن يكون صفراً أو أكثر"),
    ("ground_floor_level_m", 9, "منسوب الدور الأرضي لا يمكن أن يزيد على 5"),
])
def test_new_fields_validated_in_arabic(field, value, msg):
    with pytest.raises(ValidationError, match=msg):
        ProjectInput(**project(**{field: value}))


def test_ground_floor_level_zero_allowed():
    assert ProjectInput(**project(ground_floor_level_m=0)).ground_floor_level_m == 0


def test_fields_resolve_uncertain_checks_city_wide():
    before = check(OUTSIDE_WADI, project())
    assert before["setback_front_m"]["status"] == "uncertain"
    assert before["ground_floor_level_m"]["status"] == "uncertain"
    after = check(OUTSIDE_WADI, project(street_width_m=20, ground_floor_level_m=0.5))
    assert after["setback_front_m"]["status"] == "compliant" and after["setback_front_m"]["limit"] == 4
    assert after["ground_floor_level_m"]["status"] == "compliant"  # between 0.30 and 1.20 m
    assert check(OUTSIDE_WADI, project(ground_floor_level_m=1.5))["ground_floor_level_m"]["status"] == "conflict"


def test_courtyard_and_unit_area_resolve_wadi_checks():
    m = check(INSIDE_T52, project(has_courtyard=False, avg_unit_area_m2=150, parking_spaces=24))
    cov, park = m["coverage_ratio"], m["parking_per_unit"]
    assert {s["value"] for s in cov["sources"]} == {65, 60} and cov["status"] == "compliant"
    assert {s["value"] for s in park["sources"]} == {1.5, 2} and park["status"] == "compliant"


# --- what-if -----------------------------------------------------------------------------------

def whatif(base, variant, geom=OUTSIDE_WADI):
    r = client.post("/api/whatif", json={"parcel_geometry": geom, "base": base, "variant": variant})
    assert r.status_code == 200, r.text
    return r.json()


def by_metric(diff):
    return {d["metric"]: d for d in diff}


def test_whatif_resolves_a_conflict():
    b = whatif(project(setbacks={"side": 1}, street_width_m=20), project(setbacks={"side": 2.5}, street_width_m=20))
    d = by_metric(b["diff"])["setback_side_m"]
    assert (d["status_before"], d["status_after"], d["change"], d["change_ar"]) == ("conflict", "compliant", "better", "تحسّن")
    assert (d["value_before"], d["value_after"], d["value_change"]) == (1, 2.5, 1.5)
    assert b["base"]["summary"]["conflict"] == 1 and b["variant"]["summary"]["conflict"] == 0
    assert b["diff_summary"] == "البديل يحل تعارضًا واحدًا."
    assert b["disclaimer"].startswith("تقرير استرشادي")


def test_whatif_makes_things_worse_and_same():
    b = whatif(project(street_width_m=20), project(built_footprint_m2=3000, street_width_m=20))  # ~74 % coverage
    m = by_metric(b["diff"])
    assert m["coverage_ratio"]["change"] == "worse" and m["coverage_ratio"]["status_after"] == "conflict"
    assert m["setback_side_m"]["change"] == "same"
    assert b["diff_summary"] == "البديل يضيف تعارضًا واحدًا."


def test_whatif_six_floors_tightens_the_side_setback():
    # 2.5 m is enough up to five floors, not above (MoMAH clause 2-4 item 4)
    b = whatif(project(setbacks={"side": 2.5}, street_width_m=20), project(floors=6, building_height_m=21,
                                                                         setbacks={"side": 2.5}, street_width_m=20))
    d = by_metric(b["diff"])["setback_side_m"]
    assert (d["status_before"], d["status_after"]) == ("compliant", "conflict")


def test_whatif_identical_projects():
    b = whatif(project(), project())
    assert all(d["change"] == "same" for d in b["diff"])
    assert b["diff_summary"] == "البديل لا يغيّر عدد التعارضات، ولا يغيّر حالة أي بند."


def test_whatif_invalid_parcel_is_422():
    r = client.post("/api/whatif", json={"parcel_geometry": square(39.2, 21.5), "base": project(), "variant": project()})
    assert r.status_code == 422 and "خارج نطاق" in r.json()["detail"]


@pytest.mark.parametrize("resolved, added, text", [
    (2, 1, "البديل يحل تعارضين ويضيف واحدًا."),
    (3, 0, "البديل يحل 3 تعارضات."),
    (0, 2, "البديل يضيف تعارضين."),
    (1, 2, "البديل يحل تعارضًا واحدًا ويضيف اثنين."),
])
def test_diff_summary_wording(resolved, added, text):
    diff = ([{"status_before": "conflict", "status_after": "compliant", "change": "better"}] * resolved
            + [{"status_before": "compliant", "status_after": "conflict", "change": "worse"}] * added)
    assert diff_summary(diff) == text


def test_range_requirement_binds_the_nearest_limit():
    # ministry guide: ground floor between 0.30 and 1.20 m above the sidewalk
    low = check(OUTSIDE_WADI, project(ground_floor_level_m=0.2))["ground_floor_level_m"]
    assert (low["status"], low["limit"], low["operator"], low["margin"]) == ("conflict", 0.3, ">=", -0.1)
    high = check(OUTSIDE_WADI, project(ground_floor_level_m=1.5))["ground_floor_level_m"]
    assert (high["status"], high["limit"], high["operator"]) == ("conflict", 1.2, "<=")


def test_guides_that_cannot_be_met_together_are_always_referred():
    # inside T5.2: at most 0.15 m (code) vs at least 0.30 m (ministry), whatever the value
    for v in (0.1, 0.5):
        g = check(INSIDE_T52, project(ground_floor_level_m=v))["ground_floor_level_m"]
        assert g["status"] == "uncertain" and "لا يمكن تحقيقهما معاً" in g["audit"]


def test_violation_with_an_unresolved_permissive_guide_is_referred():
    # 1 space per flat: below the ministry's 1.5; T5.2 may ask only 1 (unit area not given)
    p = check(INSIDE_T52, project(parking_spaces=12))["parking_per_unit"]
    assert p["status"] == "uncertain" and "مساحة الوحدة" in p["audit"]


def test_whatif_draws_the_variant_building():
    r = client.post("/api/whatif", json={"parcel_geometry": OUTSIDE_WADI, "front_side": "S",
                                          "base": project(), "variant": project(building_height_m=18, built_footprint_m2=1200)})
    b = r.json()["variant_building"]
    assert b["geometry"]["type"] == "Polygon" and b["properties"]["height_m"] == 18
    assert b["properties"]["fits"] is True and b["properties"]["footprint_m2"] == pytest.approx(1200, rel=0.01)
    too_big = client.post("/api/whatif", json={"parcel_geometry": OUTSIDE_WADI, "front_side": "S", "base": project(),
                                                "variant": project(built_footprint_m2=3900)}).json()["variant_building"]
    assert too_big["properties"]["fits"] is False  # larger than the area inside the setbacks
    assert "variant_building" not in whatif(project(), project())  # no front side given
