"""POST /api/check: the user's project against the guides that apply to the parcel. Nothing is stored."""
from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from app.core.schemas import CheckRequest
from app.gis.spatial_join import parcel_info
from app.ingest.requirements_store import requirements_for
from app.ingest.versioning import active_guides, newer_unverified
from app.rules.compliance import DISCLAIMER, check, not_covered, summary

router = APIRouter()


def run_check(req: CheckRequest) -> dict:
    info = parcel_info(req.parcel_geometry)  # raises ValueError with an Arabic message
    project = req.project
    guides = active_guides([z["zone_id"] for z in info["zones"]], project.land_use)
    inputs = {**req.conditions.model_dump(), "floors": project.floors}
    reqs, notes = [], []
    for g in guides:
        r, a = requirements_for(g, project.land_use, inputs)
        reqs += r
        notes += a
    results = check(project, info, reqs, guides)
    return {
        "parcel_info": info,
        "guides": [{"guide_id": g.guide_id, "name": g.short_name or g.name, "version": g.version,
                    "issuing_authority": g.issuing_authority, "url": g.source_url} for g in guides],
        "results": [asdict(r) for r in results],
        "summary": summary(results),
        "not_covered": not_covered(results),
        "notes": list(dict.fromkeys(notes + [n["message"] for n in newer_unverified(guides)])),
        "disclaimer": DISCLAIMER,
    }


@router.post("/check")
def check_project(req: CheckRequest):
    try:
        return run_check(req)
    except ValueError as e:
        raise HTTPException(422, str(e))
