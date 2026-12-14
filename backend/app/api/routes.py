import json

from fastapi import APIRouter, HTTPException

from app.agent.graph import build_graph
from app.core.schemas import AnalyzeRequest, Guide, ParcelInfoRequest
from app.gis.spatial_join import districts, load_layer, parcel_info
from app.ingest.versioning import load_registry, save_registry

router = APIRouter()
_graph = build_graph()


@router.post("/analyze")
def analyze(req: AnalyzeRequest):
    try:
        out = _graph.invoke({"request": req.model_dump(), "audit": []})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return out["report"]


def _norm(t: str) -> str:
    t = (t or "").strip()
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي")):
        t = t.replace(a, b)
    return t.removeprefix("حي ").strip().lower()


@router.get("/zones")
def zones_layer():
    """Guide zones as GeoJSON (EPSG:4326) for the map. Each feature says how reliable its boundary is."""
    z = load_layer("sample_zones.geojson").to_crs("EPSG:4326")
    return json.loads(z.to_json(drop_id=True))


@router.post("/parcel/info")
def parcel_information(req: ParcelInfoRequest):
    """Area, perimeter, district and the zones a drawn parcel falls in (EPSG:32638). Not stored."""
    try:
        return parcel_info(req.parcel_geometry)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/districts")
def search_districts(q: str = "", limit: int = 8):
    """Search Riyadh districts (OpenStreetMap, ODbL) by Arabic or English name; returns bbox to fly to."""
    d = districts()
    if d.empty:
        return []
    wgs = d.to_crs("EPSG:4326")
    nq = _norm(q)
    out = []
    for _, row in wgs.iterrows():
        en = row.get("name_en") if isinstance(row.get("name_en"), str) else None
        if nq and nq not in _norm(row["name"]) and nq not in (en or "").lower():
            continue
        x0, y0, x1, y1 = row.geometry.bounds
        out.append({"name": row["name"], "name_en": en, "bbox": [x0, y0, x1, y1]})
        if len(out) >= limit:
            break
    return out


@router.get("/guides", response_model=list[Guide])
def list_guides():
    return load_registry()


@router.post("/guides", response_model=Guide)
def add_guide(guide: Guide):
    guides = load_registry()
    if any(g.guide_id == guide.guide_id for g in guides):
        raise HTTPException(409, "guide_id exists")
    # A guide enters the analysis only once its requirements are extracted and checked
    from app.core.config import settings
    from app.core.schemas import GuideStatus
    if not (settings.requirements_dir / f"{guide.guide_id}.yaml").exists():
        guide.status = GuideStatus.collected
    save_registry(guides + [guide])
    # TODO: trigger PDF parsing + reindex for this guide
    return guide
