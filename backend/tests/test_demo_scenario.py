"""End to end: the ready-made demo («جرّب مثالًا جاهزًا», docs/demo.md) through the whole analysis graph.
Values must match DEMO_PROJECT in frontend/src/pages/EnvelopePage.tsx. No network, no model: templates only."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agent.check_graph import NODES
from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]

DEMO = {"land_use": "residential", "building_height_m": 8, "floors": 2,
        "setbacks_m": {"front": 8, "side": 1, "rear": 3}, "built_footprint_m2": 1500, "total_floor_area_m2": 3000,
        "units_count": 12, "parking_spaces": 24, "avg_unit_area_m2": 150, "ground_floor_level_m": 0.5,
        "has_courtyard": False}


@pytest.fixture(scope="module")
def p002():
    fc = json.loads((ROOT / "data/gis/sample_parcels.geojson").read_text(encoding="utf-8"))
    f = next(x for x in fc["features"] if x["properties"]["parcel_id"] == "P-002")
    return f["geometry"], f["properties"]["street_width_m"]


@pytest.fixture(scope="module")
def body(p002):
    geom, street = p002
    r = client.post("/api/check", params={"explain": "true", "llm": "false"},
                    json={"parcel_geometry": geom, "project": DEMO, "conditions": {"street_width_m": street}})
    assert r.status_code == 200, r.text
    return r.json()


def test_demo_shows_all_three_statuses(body):
    m = {r["metric"]: r for r in body["results"]}
    assert body["summary"] == {"compliant": 5, "conflict": 1, "uncertain": 1, "total": 7}
    assert m["setback_side_m"]["status"] == "conflict" and m["setback_side_m"]["margin"] == -1
    assert m["ground_floor_level_m"]["status"] == "uncertain"
    for k in ("floors", "setback_front_m", "setback_rear_m", "coverage_ratio", "parking_per_unit"):
        assert m[k]["status"] == "compliant", (k, m[k]["audit"])


def test_demo_sources_explanations_and_trail(body):
    m = {r["metric"]: r for r in body["results"]}
    side = {(s["guide_id"], s["page"], s["article"]) for s in m["setback_side_m"]["sources"]}
    assert ("MOMAH-RES-2024", 22, "البند 2-4 فقرة 4") in side
    assert any(g == "RCRC-T5.2-v2.0" for g, _, _ in side)
    for r in body["results"]:
        assert r["sources"] and all(s["url"].startswith("https://") for s in r["sources"])
        assert r["explanation"]["source"] == "template" and r["explanation"]["text"]
    assert "عدّل" in m["setback_side_m"]["explanation"]["text"]
    assert "يُحال للجهة المختصة" in m["ground_floor_level_m"]["explanation"]["text"]
    assert [t["node"] for t in body["trail"]] == NODES and all(t["at"] for t in body["trail"])
    assert body["generated_at"] and any(d["file"] == "MOMAH-RES-2024.yaml" for d in body["data_versions"])


def test_demo_whatif_fixes_the_conflict(p002):
    geom, street = p002
    variant = {**DEMO, "setbacks_m": {**DEMO["setbacks_m"], "side": 2.5}}
    r = client.post("/api/whatif", json={"parcel_geometry": geom, "base": DEMO, "variant": variant,
                                         "conditions": {"street_width_m": street}, "front_side": "S"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["variant"]["summary"]["conflict"] == 0 and b["diff_summary"] == "البديل يحل تعارضًا واحدًا."
    assert b["variant_building"]["properties"]["fits"]
