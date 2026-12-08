from app.core.schemas import ProjectType
from app.gis.spatial_join import parcel_geometry, zones_for_parcel
from app.ingest.versioning import active_guides


def ids(parcel, pt=ProjectType.residential):
    return {g.guide_id for g in active_guides(zones_for_parcel(parcel_geometry(parcel, None, None)), pt)}


def test_wadi_hanifa_parcel_gets_special_and_general_latest_version():
    got = ids("P-001")
    assert {"MOMAH-RES-2024", "RCRC-T5.2-v2.0"} <= got
    assert "RCRC-T5.2-v1.0" not in got  # superseded by v2.0
    assert "RCRC-T2.1-v1.0" not in got and "RCRC-T4.1-v1.0" not in got  # other segments


def test_parcel_outside_wadi_gets_general_only():
    assert ids("P-003") == {"MOMAH-RES-2024"}


def test_commercial_project_excludes_residential_guide():
    assert ids("P-001", ProjectType.commercial) == {"RCRC-T5.2-v2.0"}
