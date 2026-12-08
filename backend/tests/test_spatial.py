from app.core.schemas import ProjectType
from app.gis.spatial_join import parcel_geometry, zones_for_parcel
from app.ingest.versioning import active_guides


def test_sample_parcel_join_and_versioning():
    zones = zones_for_parcel(parcel_geometry("P-001", None, None))
    assert zones
    ids = [g.guide_id for g in active_guides(zones, ProjectType.residential)]
    assert "SAMPLE-RES-2023" not in ids  # superseded by v2024
