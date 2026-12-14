"""MoMAH residential guide, clause 2-4 item 4 (PDF p.22, printed p.21): the setback from neighbours is
2 m for buildings of five floors or fewer and 3 m for more than five floors. Side and rear both."""
import pytest
from fastapi.testclient import TestClient

from app.agent.graph import build_graph
from app.api.envelope_route import build_envelopes
from app.core.schemas import AnalyzeRequest
from app.main import app

client = TestClient(app)


def square(lon, lat, d=0.0006):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


OUTSIDE_WADI = square(46.70, 24.80)  # the ministry guide only


def check(floors, side, rear=None):
    proj = {"land_use": "residential", "building_height_m": 3.5 * floors, "floors": floors,
            "setbacks_m": {"front": 6, "side": side, "rear": side if rear is None else rear},
            "built_footprint_m2": 1500, "units_count": 12, "parking_spaces": 18}
    r = client.post("/api/check", json={"parcel_geometry": OUTSIDE_WADI, "project": proj, "conditions": {"street_width_m": 20}})
    assert r.status_code == 200, r.text
    return {x["metric"]: x for x in r.json()["results"]}


@pytest.mark.parametrize("metric", ["setback_side_m", "setback_rear_m"])
@pytest.mark.parametrize("floors, limit", [(5, 2), (6, 3)])
def test_limit_follows_floors(metric, floors, limit):
    res = check(floors, side=2.5)[metric]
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
                                        street_width_m=20, floors=floors))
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
