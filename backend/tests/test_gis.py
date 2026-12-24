"""Parcels and maps: spatial join, drawn parcels, parcel info, 3D envelope."""
from app.core.schemas import ProjectType
from app.gis.spatial_join import parcel_geometry, zones_for_parcel
from app.ingest.versioning import active_guides
import pytest
from fastapi.testclient import TestClient
from app.gis.spatial_join import drawn_parcel
from app.main import app
from shapely.geometry import box
from app.api.envelope_route import build_envelopes
from app.core.schemas import AnalyzeRequest
from app.gis.envelope import combined_height, envelope, setback_footprint


# ----------------------------------------------------------------------
# From test_spatial.py
# ----------------------------------------------------------------------

def ids(parcel, pt=ProjectType.residential):
    return {g.guide_id for g in active_guides(zones_for_parcel(parcel_geometry(parcel, None, None)), pt)}


def test_wadi_hanifa_parcel_gets_special_and_general_latest_version():
    got = ids("P-001")
    assert {"MOMAH-RES-2024", "RCRC-WH-T5.2-2024"} <= got
    assert "RCRC-T5.2-v1.0" not in got  # superseded by v2.0
    assert "RCRC-T2.1-v1.0" not in got and "RCRC-T4.1-v1.0" not in got  # other segments


def test_parcel_outside_wadi_gets_general_only():
    assert ids("P-003") == {"MOMAH-RES-2024"}


def test_commercial_project_excludes_residential_guide():
    assert ids("P-001", ProjectType.commercial) == {"RCRC-WH-T5.2-2024"}


# ----------------------------------------------------------------------
# From test_drawn_parcel.py
# User-drawn parcels: validation, district lookup from OpenStreetMap, and the full pipeline.
# ----------------------------------------------------------------------

client = TestClient(app)


def square(lon, lat, d=0.0004):  # ~40 m x ~44 m around (lon, lat)
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


def test_drawn_parcel_in_wadi_hanifa_zone_gets_special_guide_and_district():
    r = client.post("/api/analyze", json={"parcel_geometry": square(46.605, 24.695), "front_side": "S",
                                          "project_type": "residential", "street_width_m": 20})
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["parcel_id"] == "drawn"
    assert rep["parcel"]["source"] == "مرسومة من المستخدم"
    assert rep["parcel"]["district"]["source"] == "OpenStreetMap"
    ids = {g["guide_id"] for g in rep["guides"]}
    assert "RCRC-WH-T5.2-2024" in ids and "MOMAH-RES-2024" in ids


def test_drawn_parcel_envelope():
    r = client.post("/api/envelope", json={"parcel_geometry": square(46.605, 24.695), "front_side": "E",
                                           "project_type": "residential", "street_width_m": 20})
    assert r.status_code == 200, r.text
    kinds = [f["properties"]["kind"] for f in r.json()["features"]]
    assert "combined" in kinds and "parcel" in kinds


@pytest.mark.parametrize("geom,msg", [
    (square(39.2, 21.5), "خارج نطاق"),                      # Jeddah
    (square(46.70, 24.70, d=0.00001), "المدى المقبول"),     # ~1 m²
    ({"type": "Polygon", "coordinates": [[[46.7, 24.7], [46.701, 24.701], [46.701, 24.7], [46.7, 24.701], [46.7, 24.7]]]}, "غير صالح"),
])
def test_invalid_drawn_parcels_are_rejected(geom, msg):
    with pytest.raises(ValueError, match=msg):
        drawn_parcel(geom, "S")


def test_district_search_arabic_and_english():
    ar = client.get("/api/districts", params={"q": "الخزامى"}).json()
    assert ar and ar[0]["name"] == "الخزامى" and len(ar[0]["bbox"]) == 4
    en = client.get("/api/districts", params={"q": "khuzama"}).json()
    assert en and en[0]["name"] == "الخزامى"


# ----------------------------------------------------------------------
# From test_parcel_info.py
# POST /api/parcel/info: area, perimeter, district and the zones a drawn parcel falls in.
# ----------------------------------------------------------------------

client = TestClient(app)


def square(lon, lat, d=0.0004):  # ~40 m x ~44 m with its south-west corner at (lon, lat)
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


def info(geom):
    return client.post("/api/parcel/info", json={"parcel_geometry": geom})


def zone(body, zone_id):
    return next(z for z in body["zones"] if z["zone_id"] == zone_id)


def test_parcel_inside_one_wadi_zone():
    r = info(square(46.605, 24.695))
    assert r.status_code == 200, r.text
    b = r.json()
    # ~40.5 m x ~44.4 m in UTM 38N
    assert 1700 < b["area_m2"] < 1900 and 160 < b["perimeter_m"] < 180
    assert b["centroid"] == pytest.approx([46.6052, 24.6952], abs=1e-4)
    t52 = zone(b, "Z-WH-T5.2")
    assert t52["overlap_pct"] == 100.0 and t52["overlap_m2"] == pytest.approx(b["area_m2"], abs=0.2)
    assert t52["data_quality"] == "approximate"
    assert "RCRC-WH-T5.2-2024" in {g["guide_id"] for g in t52["guides"]}
    city = zone(b, "Z-RIYADH")
    assert city["data_quality"] == "synthetic" and "MOMAH-RES-2024" in {g["guide_id"] for g in city["guides"]}
    assert b["on_boundary"] is False


def test_parcel_across_two_zones_is_flagged():
    # centred on the corner where T4.1 (north) and T5.2 (south) meet
    b = info(square(46.5898, 24.7198)).json()
    t41, t52 = zone(b, "Z-WH-T4.1"), zone(b, "Z-WH-T5.2")
    assert 0 < t41["overlap_pct"] < 100 and 0 < t52["overlap_pct"] < 100
    assert t41["overlap_m2"] + t52["overlap_m2"] < b["area_m2"]  # the rest lies outside both
    assert b["on_boundary"] is True


def test_parcel_outside_all_wadi_zones_gets_city_zone_only():
    b = info(square(46.70, 24.80)).json()
    assert [z["zone_id"] for z in b["zones"]] == ["Z-RIYADH"]
    assert b["on_boundary"] is False


def test_only_latest_version_of_a_guide_is_listed():
    b = info(square(46.605, 24.695)).json()
    ids = [g["guide_id"] for z in b["zones"] for g in z["guides"]]
    assert len(ids) == len(set(ids))
    assert all(g["version"] for z in b["zones"] for g in z["guides"])


@pytest.mark.parametrize("geom, msg", [
    ({"type": "Polygon", "coordinates": [[[46.7, 24.7], [46.701, 24.701], [46.701, 24.7], [46.7, 24.701], [46.7, 24.7]]]},
     "أضلاع القطعة تتقاطع"),                                   # bow-tie
    (square(46.70, 24.70, d=0.00003), "خارج المدى المقبول"),   # ~10 m²
    (square(46.70, 24.70, d=0.012), "خارج المدى المقبول"),     # ~1.6 km²
    ({"type": "Point", "coordinates": [46.7, 24.7]}, "مضلعاً واحداً"),
    (square(39.2, 21.5), "خارج نطاق"),                          # Jeddah
])
def test_invalid_parcels_get_arabic_422(geom, msg):
    r = info(geom)
    assert r.status_code == 422 and msg in r.json()["detail"]


def test_zones_layer_carries_data_quality():
    fc = client.get("/api/zones").json()
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == 4
    q = {f["properties"]["zone_id"]: f["properties"]["data_quality"] for f in fc["features"]}
    assert q == {"Z-RIYADH": "synthetic", "Z-WH-T2.1": "approximate", "Z-WH-T4.1": "approximate", "Z-WH-T5.2": "approximate"}
    assert "official" not in q.values()


# ----------------------------------------------------------------------
# From test_envelope.py
# ----------------------------------------------------------------------

def test_setbacks_shrink_rectangle_by_role():
    fp = setback_footprint(box(0, 0, 30, 40), "S", front=6, side=2, rear=2)
    assert fp.bounds == pytest.approx((2, 6, 28, 38))


def test_envelope_height_from_floors_and_coverage_note():
    e = envelope(box(0, 0, 30, 40), "S", {"floors": 2, "coverage_ratio": 60})
    assert e["height_m"] == 8 and e["max_footprint_m2"] == pytest.approx(720)


def test_parcel_envelopes_end_to_end():
    fc = build_envelopes(AnalyzeRequest(parcel_id="P-001", project_type="residential", has_courtyard=False,
                                        building_type="apartment"))
    kinds = [f["properties"]["kind"] for f in fc["features"]]
    assert kinds.count("guide") == 2 and "combined" in kinds and "parcel" in kinds
    combined = next(f["properties"] for f in fc["features"] if f["properties"]["kind"] == "combined")
    assert combined["values"]["setback_front_m"] == 6 and combined["values"]["coverage_ratio"] == 60
    assert any("منسوب الدور الأرضي" in n for n in combined["notes"])  # conflict listed, not resolved


def heights(**request):
    fc = build_envelopes(AnalyzeRequest(project_type="residential", has_courtyard=False, building_type="apartment",
                                        **request))
    return {f["properties"]["guide_id"] or "combined": f["properties"] for f in fc["features"]
            if f["properties"]["kind"] != "parcel"}


def test_combined_height_is_the_lowest_guide_height():
    """The ministry guide gives metres (23), Wadi Hanifa T5.2 gives floors (2): the combined volume keeps to both."""
    h = heights(parcel_id="P-002")
    assert h["MOMAH-RES-2024"]["height_m"] == 23 and h["RCRC-WH-T5.2-2024"]["height_m"] == 8
    assert h["combined"]["height_m"] == 8 and h["combined"]["height_estimated"]
    assert any("الارتفاع مقدّر" in n for n in h["combined"]["notes"])


def test_a_guides_minimum_is_not_drawn_as_its_limit():
    """Sports Boulevard T6 asks for at least 5 floors and allows 12."""
    h = heights(parcel_id="P-003", area_code="Z-SBD-T6")
    assert h["SBD-T6-v1.3"]["values"]["floors"] == 12 and h["SBD-T6-v1.3"]["height_m"] == 48
    assert h["combined"]["height_m"] == 23 and not h["combined"]["height_estimated"]


def test_no_combined_height_when_guides_conflict_on_it():
    assert combined_height({"أ": {"floors": 2}, "ب": {"floors": 12}}, conflict=True)[0] is None
    assert combined_height({"أ": {"floors": 5}, "ب": {"height_m": 20}}) == (20, None, False)
