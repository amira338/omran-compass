"""POST /api/parcel/info: area, perimeter, district and the zones a drawn parcel falls in."""
import pytest
from fastapi.testclient import TestClient

from app.main import app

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
    assert "RCRC-T5.2-v2.0" in {g["guide_id"] for g in t52["guides"]}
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
