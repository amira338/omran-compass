"""GET /api/project-options: the choices of the project form that come from the guides themselves.

Only what the analysis can really use is offered: activities whose guide has a checked table, and special areas
with at least one checked guide.
"""
from fastapi import APIRouter

from app.core.schemas import GuideStatus
from app.gis.areas import declared_areas
from app.ingest.activities import in_use
from app.ingest.versioning import load_registry

router = APIRouter()


@router.get("/project-options")
def project_options():
    guides = [g for g in load_registry() if g.status == GuideStatus.verified]
    used = {z for g in guides for z in g.zone_ids}
    return {"activities": in_use(guides),
            "areas": [{"zone_id": a["zone_id"], "name": a["name"], "group": a["group"]}
                      for a in declared_areas() if a["zone_id"] in used]}
