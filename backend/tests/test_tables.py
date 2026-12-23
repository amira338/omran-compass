"""The requirement tables (data/guides/requirements): well formed, tied to real pages, and applied to the right
project (villa or flats, special area, activity). Values were read from the rendered pages of the guides."""
import re

import pytest
import yaml
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.schemas import GuideStatus, ProjectType
from app.ingest.activities import labels, named_in
from app.ingest.requirements_store import INPUT_LABELS, MissingInput, evaluate, rule_inputs
from app.ingest.versioning import active_guides, load_registry
from app.main import app
from app.rules.compliance import METRICS
from app.rules.engine import load_rules

client = TestClient(app)
TABLES = sorted(settings.requirements_dir.glob("*.yaml"))
GUIDES = {g.guide_id: g for g in load_registry()}


def square(lon, lat, d):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


SMALL = square(46.70, 24.80, 0.0002)  # about 450 m², city-wide guides only


def check(geom=SMALL, **kw):
    project = {"land_use": "residential", "building_height_m": 10, "floors": 2,
               "setbacks_m": {"front": 6, "side": 2, "rear": 2}, "built_footprint_m2": 250,
               "units_count": 1, "parking_spaces": 2, "ground_floor_level_m": 0.3, "street_width_m": 20, **kw}
    r = client.post("/api/check", json={"parcel_geometry": geom, "project": project})
    assert r.status_code == 200, r.text
    b = r.json()
    return b, {x["metric"]: x for x in b["results"]}


@pytest.mark.parametrize("path", TABLES, ids=[p.stem for p in TABLES])
def test_table_is_well_formed(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    g = GUIDES[path.stem]
    assert data["guide_id"] == path.stem and (g.status == GuideStatus.verified or not data["requirements"])
    if data["requirements"] and g.scope.value == "special":
        assert g.zone_ids, "a special code with no zone would apply to the whole city"
    probe = {k: 1 for k in INPUT_LABELS} | {"building_type": "villa", "activity": "x", "activity_kind": "x"}
    assert set(g.activities) <= set(labels())
    for r in data["requirements"]:
        assert r["metric"] in METRICS and r["metric"] in load_rules()["metrics"]
        assert r["operator"] in ("<=", ">=", "=") and ("value" in r) != ("value_expr" in r)
        assert set(r.get("applies_to", [])) <= {t.value for t in ProjectType}
        if r.get("value") is None and "value_expr" not in r:
            assert r.get("note"), "a record with no single number says why"
        for expr in filter(None, (r.get("when"), r.get("value_expr"))):
            evaluate(expr, probe)
        if re.search(r"activity(_kind)? ", r.get("when") or ""):
            assert named_in(r["when"]), "a condition on the activity names a known activity"
    for r in data["requirements"] + data.get("other", []) + ([data["refers"]] if data.get("refers") else []):
        c = r["citation"]
        assert c["article"] and 1 <= c["page"] and (g.pages is None or c["page"] <= g.pages)


def test_every_verified_special_code_is_tied_to_an_area():
    assert not [g.guide_id for g in GUIDES.values()
                if g.status == GuideStatus.verified and g.scope.value == "special" and not g.zone_ids]


# --- villa or block of flats ------------------------------------------------------------------------

def test_villa_gets_the_villa_clause():
    _, m = check(building_type="villa")
    assert m["coverage_ratio"]["limit"] == 75 and m["setback_side_m"]["limit"] == 1.5
    assert m["height_m"]["limit"] == 14 and m["floors"]["limit"] == 2 and m["setback_front_m"]["limit"] == 4
    assert {s["page"] for s in m["coverage_ratio"]["sources"]} == {18}


def test_villa_front_setback_on_a_wide_street():
    _, m = check(building_type="villa", street_width_m=40)
    assert m["setback_front_m"]["limit"] == 6


@pytest.mark.parametrize("d, spaces", [(0.00018, 1), (0.0002, 2)])  # about 360 and 450 m²
def test_villa_parking_follows_the_land_area(d, spaces):
    _, m = check(square(46.70, 24.80, d), building_type="villa", built_footprint_m2=200)
    assert m["parking_per_unit"]["limit"] == spaces


def test_building_type_is_inferred_only_where_the_guide_defines_it():
    kind = lambda floors, units, **k: rule_inputs(ProjectType.residential, floors=floors, units_count=units, **k)["building_type"]  # noqa: E731
    assert kind(2, 1) == "villa" and kind(4, 8) == "apartment"
    assert kind(3, 1) is None and kind(2, 6) is None and kind(None, None) is None
    assert kind(4, 8, building_type="villa") == "villa"  # what the user says wins
    assert rule_inputs(ProjectType.mixed)["building_type"] == "apartment"


def test_unknown_building_type_is_referred_not_guessed():
    _, m = check(floors=3)
    assert m["coverage_ratio"]["status"] == "uncertain" and "نوع المبنى" in m["coverage_ratio"]["audit"]


def test_known_part_of_a_condition_settles_it():
    assert evaluate("building_type == 'villa' and street_width_m < 30", {"building_type": "apartment"}) is False
    with pytest.raises(MissingInput):
        evaluate("building_type == 'villa' and street_width_m < 30", {"building_type": "villa"})


# --- special areas ----------------------------------------------------------------------------------

def test_special_code_enters_only_when_the_area_is_chosen():
    b, _ = check()
    assert [g["guide_id"] for g in b["guides"]] == ["MOMAH-RES-2024"]
    b, m = check(area_code="Z-RUC-VILLA-A")
    assert {g["guide_id"] for g in b["guides"]} == {"MOMAH-RES-2024", "RCRC-RUC-VILLA-A"}
    assert m["coverage_ratio"]["limit"] == 60 and m["height_m"]["limit"] == 11
    assert any("حسب اختيارك" in n for n in b["notes"]) and any("تاريخ السريان غير مذكور" in n for n in b["notes"])


def test_exact_and_minimum_front_setbacks_that_clash_are_referred():
    # a 40 m street: 6 m at least in the ministry guide; the Riyadh code asks for exactly 6 m: both can be met
    _, m = check(area_code="Z-RUC-VILLA-A", street_width_m=40)
    assert m["setback_front_m"]["status"] == "compliant"
    _, m = check(area_code="Z-RUC-VILLA-A", setbacks_m={"front": 7, "side": 2, "rear": 2})
    assert m["setback_front_m"]["status"] == "conflict"


def test_unknown_area_is_rejected():
    r = client.post("/api/analyze", json={"parcel_geometry": SMALL, "project_type": "residential", "area_code": "Z-X"})
    assert r.status_code == 400


def test_analysis_and_check_use_the_same_guides():
    r = client.post("/api/analyze", json={"parcel_geometry": SMALL, "project_type": "residential", "floors": 2,
                                          "units_count": 1, "area_code": "Z-SBD-T3.1"}).json()
    b, _ = check(area_code="Z-SBD-T3.1")
    assert {g["guide_id"] for g in r["guides"]} == {g["guide_id"] for g in b["guides"]}


# --- activities ------------------------------------------------------------------------------------

def test_activity_guides_enter_only_for_their_activity():
    with_activity = [g for g in GUIDES.values() if g.activities and g.status == GuideStatus.verified]
    plain = {g.guide_id for g in active_guides([], ProjectType.commercial)}
    assert not plain & {g.guide_id for g in with_activity}
    for g in with_activity:
        for key in g.activities:
            assert g.guide_id in {x.guide_id for x in active_guides(g.zone_ids, ProjectType.commercial, activity=key)}
            assert g.guide_id not in {x.guide_id for x in active_guides(g.zone_ids, ProjectType.residential, activity=key)}


def test_form_options_offer_only_what_is_used():
    o = client.get("/api/project-options").json()
    zones = {z for g in GUIDES.values() if g.status == GuideStatus.verified for z in g.zone_ids}
    assert o["areas"] and {a["zone_id"] for a in o["areas"]} <= zones
    keys = {a["key"] for a in o["activities"]}
    assert {k for g in GUIDES.values() if g.status == GuideStatus.verified for k in g.activities} <= keys <= set(labels())
    assert "office" in keys and all(a["label"] == labels()[a["key"]] for a in o["activities"])


BIG = square(46.70, 24.80, 0.0004)  # about 1,800 m²


@pytest.mark.parametrize("activity, area, limit", [
    ("office", "Z-SBD-T5.1", 40), ("office", "Z-SBD-T5.2", 24), ("restaurant", "Z-SBD-T5.1", 80),
    ("clinic", "Z-SBD-T6", 4), ("supermarket", "Z-SBD-T5.3", 50), ("shop", "Z-SBD-T5.3TOD", 10),
    ("drivethru", "Z-WH-T5.2", 40)])
def test_commercial_parking_follows_the_activity(activity, area, limit):
    _, m = check(BIG, land_use="commercial", activity=activity, area_code=area, total_floor_area_m2=1000,
                 parking_spaces=100)
    assert m["parking_spaces"]["limit"] == pytest.approx(limit) and m["parking_spaces"]["status"] == "compliant"
    _, m = check(BIG, land_use="commercial", activity=activity, area_code=area, total_floor_area_m2=1000,
                 parking_spaces=3)
    assert m["parking_spaces"]["status"] == "conflict"


def test_commercial_parking_without_an_activity_is_referred():
    _, m = check(BIG, land_use="commercial", area_code="Z-SBD-T5.1", total_floor_area_m2=1000)
    assert m["parking_spaces"]["status"] == "uncertain" and "نوع النشاط" in m["parking_spaces"]["audit"]


def test_mixed_parking_adds_flats_and_activity():
    _, m = check(BIG, land_use="mixed", activity="shop", activity_area_m2=200, area_code="Z-SBD-T5.1",
                 units_count=10, parking_spaces=16)
    assert 16 in {s["value"] for s in m["parking_spaces"]["sources"]}  # 10 flats + 3 per 100 m² of 200 m²


def test_value_the_guide_lets_you_go_beyond_is_referred_not_a_violation():
    _, m = check(SMALL, land_use="commercial", area_code="Z-SBD-T5.1")  # 450 m² where the guide draws 30 x 30
    assert m["parcel_area_m2"]["status"] == "uncertain" and "بموافقة مشروطة" in m["parcel_area_m2"]["audit"]
    farm = dict(land_use="commercial", area_code="Z-WH-T2.2")
    _, m = check(BIG, **farm, built_footprint_m2=230)  # about 13%: up to 15% with a see-through fence
    assert m["coverage_ratio"]["status"] == "uncertain" and "سياج نافذ" in m["coverage_ratio"]["audit"]
    _, m = check(BIG, **farm, built_footprint_m2=600)
    assert m["coverage_ratio"]["status"] == "conflict"


@pytest.mark.parametrize("area", ["Z-WH-T4.1", "Z-WH-T4.2"])
def test_wadi_urban_codes_tell_the_building_kinds_apart(area):
    def limits(**kw):
        _, m = check(BIG, area_code=area, floors=3, **kw)
        own = lambda k: {s["value"] for s in m[k]["sources"] if s["guide_id"].startswith("RCRC-WH")}  # noqa: E731
        return own("coverage_ratio"), own("parking_per_unit"), own("setback_side_m")
    assert limits(building_type="villa", units_count=1) == ({75}, {2}, {2})
    assert limits(building_type="villa", units_count=4, has_courtyard=False) == ({70}, {1}, {None})
    assert limits(building_type="apartment", units_count=8, has_courtyard=True, avg_unit_area_m2=150) == ({75}, {2}, {2})


def test_area_whose_code_says_nothing_about_the_project_is_named():
    b, _ = check(land_use="commercial", area_code="Z-RUC-VILLA-A")
    assert any("لا يحدد أرقاماً" in n for n in b["notes"])


def test_parcel_area_is_never_sent_to_the_model():
    from app.report.explain import explain
    seen = []

    class P:
        name = model = "x"

        def structured(self, *a, **k):
            seen.append(str(a) + str(k))
            raise RuntimeError
    b, _ = check(BIG, land_use="commercial", area_code="Z-SBD-T5.1")
    assert any(r["metric"] == "parcel_area_m2" for r in b["results"])
    out, _ = explain(b["results"], {}, P())
    assert out["parcel_area_m2"]["text"] and not any("parcel_area_m2" in s for s in seen)


# --- activity guides of the ministry ----------------------------------------------------------------

@pytest.mark.parametrize("activity, given, metric, limit, status", [
    ("warehouse_s1", {"building_height_m": 25}, "height_m", 24, "conflict"),
    ("warehouse_s1", {"building_height_m": 7}, "height_m", 8, "conflict"),
    ("warehouse_s1", {}, "setback_side_m", 3, "conflict"),
    ("warehouse_s2", {}, "setback_side_m", 3, "uncertain"),  # S2 may be built on two of its boundaries
    ("factory_plan", {}, "setback_front_m", 13, "conflict"),
    ("factory_support", {"building_height_m": 22}, "height_m", 20, "uncertain"),  # higher with an approval
    ("factory_commercial", {"activity_area_m2": 700}, "activity_area_m2", 600, "conflict"),
    ("school_primary", {"floors": 4}, "floors", 3, "conflict"),
    ("school_upper", {"floors": 4}, "floors", 4, "compliant"),
    ("event_hall", {"total_floor_area_m2": 510, "parking_spaces": 30}, "parking_spaces", 21, "compliant"),
    ("spa", {"activity_area_m2": 50}, "activity_area_m2", 72, "uncertain"),  # enough inside an existing building
    ("spa", {"activity_area_m2": 30}, "activity_area_m2", 72, "conflict"),
    ("vehicle_depot", {}, "coverage_ratio", 10, "conflict"),
    ("goods_transport", {}, "parcel_area_m2", 600, "conflict"),
])
def test_ministry_activity_numbers(activity, given, metric, limit, status):
    b, m = check(land_use="commercial", activity=activity, **{"total_floor_area_m2": 500, **given})
    assert (m[metric]["limit"], m[metric]["status"]) == (limit, status), m[metric]
    assert all(s["page"] and s["article"] for s in m[metric]["sources"])


def test_an_activity_counts_as_its_kind_in_the_area_codes():
    assert rule_inputs(ProjectType.commercial, activity="event_hall")["activity_kind"] == "assembly"
    assert rule_inputs(ProjectType.commercial, activity="office")["activity_kind"] == "office"
    assert rule_inputs(ProjectType.residential, activity="office")["activity_kind"] is None
    _, m = check(BIG, land_use="commercial", activity="tobacco_shop", area_code="Z-SBD-T5.1", total_floor_area_m2=1000)
    assert m["parking_spaces"]["limit"] == 30 and "المحلات" in m["parking_spaces"]["sources"][0]["note"]


def test_a_guide_that_defers_to_the_area_rules_says_so():
    b, m = check(land_use="commercial", activity="hotel")
    assert "MOMAH-HOSPITALITY" in {g["guide_id"] for g in b["guides"]} and not m
    assert any("مرافق الضيافة" in n and "نظام البناء المعتمد" in n for n in b["notes"])


def test_fuel_station_and_paid_parking():
    _, m = check(land_use="commercial", activity="fuel_b", total_floor_area_m2=500)
    assert [m[k]["limit"] for k in ("parcel_area_m2", "coverage_ratio", "street_width_m")] == [500, 30, 30]
    _, m = check(land_use="commercial", activity="paid_parking", total_floor_area_m2=500)
    assert m["parcel_area_m2"]["limit"] == 500 and m["parcel_area_m2"]["status"] == "conflict"
