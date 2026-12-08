import pytest
from shapely.geometry import box

from app.api.envelope_route import build_envelopes
from app.core.schemas import AnalyzeRequest
from app.gis.envelope import envelope, setback_footprint


def test_setbacks_shrink_rectangle_by_role():
    fp = setback_footprint(box(0, 0, 30, 40), "S", front=6, side=2, rear=2)
    assert fp.bounds == pytest.approx((2, 6, 28, 38))


def test_envelope_height_from_floors_and_coverage_note():
    e = envelope(box(0, 0, 30, 40), "S", {"floors": 2, "coverage_ratio": 60})
    assert e["height_m"] == 8 and e["max_footprint_m2"] == pytest.approx(720)


def test_parcel_envelopes_end_to_end():
    fc = build_envelopes(AnalyzeRequest(parcel_id="P-001", project_type="residential", has_courtyard=False))
    kinds = [f["properties"]["kind"] for f in fc["features"]]
    assert kinds.count("guide") == 2 and "combined" in kinds and "parcel" in kinds
    combined = next(f["properties"] for f in fc["features"] if f["properties"]["kind"] == "combined")
    assert combined["values"]["setback_front_m"] == 6 and combined["values"]["coverage_ratio"] == 60
    assert any("منسوب الدور الأرضي" in n for n in combined["notes"])  # conflict listed, not resolved
