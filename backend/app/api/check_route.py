"""POST /api/check and /api/whatif: the user's project against the guides that apply to the parcel.

Verdicts are rule-based only (rules/compliance.py); no language model takes part in them. With
?explain=true a language model may word the explanations, never the verdicts. Nothing is stored.
"""
import math
from dataclasses import asdict

import geopandas as gpd
from fastapi import APIRouter, HTTPException
from shapely.affinity import scale
from shapely.geometry import mapping

from app.core.config import settings
from app.core.schemas import CheckRequest, ProjectInput, SiteConditions, WhatIfRequest
from app.gis.envelope import setback_footprint
from app.gis.spatial_join import drawn_parcel, parcel_info
from app.gis.areas import with_declared_area
from app.ingest.requirements_store import requirements_for, rule_inputs
from app.ingest.versioning import active_guides, newer_unverified
from app.rules.compliance import DISCLAIMER, check, compare, diff_summary, not_covered, summary

router = APIRouter()


def inputs_for(project: ProjectInput, conditions: SiteConditions, parcel_area_m2: float | None = None) -> dict:
    """Values conditional requirements read. What the project form says wins over request conditions."""
    pick = lambda a, b: a if a is not None else b  # noqa: E731
    return rule_inputs(
        project.land_use, parcel_area_m2=parcel_area_m2,
        street_width_m=pick(project.street_width_m, conditions.street_width_m),
        unit_area_m2=pick(project.avg_unit_area_m2, conditions.unit_area_m2),
        has_courtyard=pick(project.has_courtyard, conditions.has_courtyard),
        floors=project.floors, units_count=project.units_count, building_type=project.building_type,
        activity=project.activity, activity_area_m2=project.activity_area_m2,
        total_floor_area_m2=project.total_floor_area_m2)


def applicable(info: dict, project: ProjectInput, conditions: SiteConditions) -> dict:
    """The guides and requirements for one project on a parcel already analysed, and the project and parcel facts
    they are checked against. Shared by the check, what-if and the check graph."""
    info, area_note = with_declared_area(info, project.area_code)
    inputs = inputs_for(project, conditions, info["area_m2"])
    guides = active_guides([z["zone_id"] for z in info["zones"]], project.land_use, activity=inputs["activity"])
    reqs, notes = [], [area_note] if area_note else []
    for g in guides:
        r, a = requirements_for(g, project.land_use, inputs)
        reqs += r
        notes += a
    if project.area_code and not any(project.area_code in g.zone_ids for g in guides):
        notes.append("كود المنطقة الخاصة التي اخترتها لا يحدد أرقاماً لهذا النوع من المشاريع.")
    return {"info": info, "guides": guides, "requirements": reqs,
            "project": project.model_copy(update={"street_width_m": inputs["street_width_m"]}),
            "notes": list(dict.fromkeys(notes + [n["message"] for n in newer_unverified(guides)]))}


def evaluate(info: dict, project: ProjectInput, conditions: SiteConditions) -> dict:
    """The pure check for one project on a parcel already analysed."""
    a = applicable(info, project, conditions)
    guides = a["guides"]
    results = check(a["project"], a["info"], a["requirements"], guides)
    return {
        "guides": [{"guide_id": g.guide_id, "name": g.short_name or g.name, "version": g.version,
                    "issuing_authority": g.issuing_authority, "url": g.source_url} for g in guides],
        "results": results,
        "summary": summary(results),
        "not_covered": not_covered(results),
        "notes": a["notes"],
    }


def _out(ev: dict) -> dict:
    return {**ev, "results": [asdict(r) for r in ev["results"]]}


def run_check(req: CheckRequest) -> dict:
    info = parcel_info(req.parcel_geometry)  # raises ValueError with an Arabic message
    return {"parcel_info": info, **_out(evaluate(info, req.project, req.conditions)), "disclaimer": DISCLAIMER}


def building_shape(geojson: dict, front_side: str, project: ProjectInput) -> dict | None:
    """The project drawn as a block for the map (EPSG:32638 maths, returned in WGS84): the parcel inside the
    project's own setbacks, shrunk about its centre to the declared ground-floor area. A sketch, not a design."""
    parcel = drawn_parcel(geojson, front_side).geometry.iloc[0]
    s = project.setbacks_m
    area = setback_footprint(parcel, front_side, s.front, s.side, s.rear)
    if area.is_empty or area.area <= 0:
        return None
    fits = project.built_footprint_m2 <= area.area + 0.5
    shape = scale(area, *(2 * [math.sqrt(project.built_footprint_m2 / area.area)]), origin="centroid") if fits else area
    wgs = gpd.GeoSeries([shape], crs=settings.crs_metric).to_crs("EPSG:4326").iloc[0]
    return {"type": "Feature", "geometry": mapping(wgs), "properties": {
        "kind": "scenario", "height_m": project.building_height_m, "footprint_m2": round(shape.area, 1),
        "declared_footprint_m2": project.built_footprint_m2, "setback_area_m2": round(area.area, 1), "fits": fits}}


def run_whatif(req: WhatIfRequest) -> dict:
    info = parcel_info(req.parcel_geometry)
    base = evaluate(info, req.base, req.conditions)
    variant = evaluate(info, req.variant, req.conditions)
    diff = compare(base["results"], variant["results"])
    out = {"parcel_info": info, "base": _out(base), "variant": _out(variant),
           "diff": diff, "diff_summary": diff_summary(diff), "disclaimer": DISCLAIMER}
    if req.front_side:
        out["variant_building"] = building_shape(req.parcel_geometry, req.front_side, req.variant)
    return out


@router.post("/check")
def check_project(req: CheckRequest, explain: bool = False, llm: bool = True):
    """explain=true runs the analysis graph (agent/check_graph.py): the same rule-based verdicts plus the clause
    text, a short explanation per result (LLM when available and `llm`, else templates) and the node trail."""
    try:
        if explain:
            from app.agent.check_graph import run_check_graph
            return run_check_graph(req.parcel_geometry, req.project, req.conditions, use_llm=llm)
        return run_check(req)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/whatif")
def what_if(req: WhatIfRequest):
    try:
        return run_whatif(req)
    except ValueError as e:
        raise HTTPException(422, str(e))
