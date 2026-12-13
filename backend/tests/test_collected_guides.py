"""Collected (not yet extracted) guides are registered but never used in the analysis."""
from fastapi.testclient import TestClient

from app.core.schemas import GuideStatus, ProjectType
from app.ingest.versioning import active_guides, load_registry
from app.main import app

client = TestClient(app)


def test_collected_guides_are_not_active():
    collected = {g.guide_id for g in load_registry() if g.status != GuideStatus.verified}
    for pt in ProjectType:
        ids = {g.guide_id for g in active_guides(["Z-RIYADH", "Z-WH-T5.2", "Z-WH-T4.1"], pt)}
        assert not ids & collected


def test_newer_unextracted_version_is_reported_not_used():
    rep = client.post("/api/analyze", json={"parcel_id": "P-001", "project_type": "residential"}).json()
    ids = {g["guide_id"] for g in rep["guides"]}
    assert "RCRC-T5.2-v2.0" in ids  # still the verified version
    if any(g.guide_id == "RCRC-WH-T5.2-2024" for g in load_registry()):
        assert any(n["newer_id"] == "RCRC-WH-T5.2-2024" for n in rep["newer_versions"])
