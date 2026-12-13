"""User-drawn parcels: validation, district lookup from OpenStreetMap, and the full pipeline."""
import pytest
from fastapi.testclient import TestClient

from app.gis.spatial_join import drawn_parcel
from app.main import app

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
    assert "RCRC-T5.2-v2.0" in ids and "MOMAH-RES-2024" in ids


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
