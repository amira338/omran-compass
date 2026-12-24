from collections import defaultdict

import geopandas as gpd
from fastapi import APIRouter, HTTPException
from shapely.geometry import mapping

from app.agent.graph import build_graph
from app.core.config import settings
from app.core.schemas import AnalyzeRequest
from app.gis.envelope import combined_height, envelope
from app.gis.spatial_join import parcel_attributes, parcel_geometry

router = APIRouter()
_graph = build_graph()
METRICS = ("setback_front_m", "setback_side_m", "setback_rear_m", "coverage_ratio", "floors", "height_m")
CAPS = ("coverage_ratio", "floors", "height_m")  # the envelope needs their maximum; for setbacks, the minimum
HEIGHT_METRICS = ("floors", "height_m")


def _num(v):
    return None if v is None else float(v)


def _to_wgs84(geom):
    return gpd.GeoSeries([geom], crs=settings.crs_metric).to_crs("EPSG:4326").iloc[0]


def build_envelopes(req: AnalyzeRequest) -> dict:
    out = _graph.invoke({"request": req.model_dump(), "audit": []})
    report = out["report"]
    parcel_gdf = parcel_geometry(req.parcel_id, req.lon, req.lat, req.parcel_geometry, req.front_side)
    parcel = parcel_gdf.geometry.iloc[0]
    if parcel.geom_type != "Polygon":
        raise ValueError("envelope needs a parcel polygon (use parcel_id)")
    front = req.front_side or parcel_attributes(parcel_gdf).get("front_side") or "S"

    # per guide: its own values (strictest of its own records per metric)
    per_guide: dict[str, dict] = defaultdict(dict)
    pending: dict[str, list[str]] = defaultdict(list)  # values that wait for a project input
    names = {}
    for f in report["findings"]:
        for r in f["requirements"]:
            if f["metric"] not in METRICS:
                continue
            if r["value"] is None:
                if r.get("note"):
                    pending[r["citation"]["guide_id"]].append(f"{f['label']}: {r['note']}")
                continue
            # a guide's minimum floors, height or coverage is not a limit on the volume (nor a maximum setback)
            if r.get("operator") == (">=" if f["metric"] in CAPS else "<="):
                continue
            gid = r["citation"]["guide_id"]
            names[gid] = r["citation"].get("short_name") or r["citation"]["guide_name"]
            cur = per_guide[gid].get(f["metric"])
            stricter = min if f["metric"] in CAPS else max
            per_guide[gid][f["metric"]] = r["value"] if cur is None else stricter(cur, r["value"])

    features = []

    def add(kind, gid, name, values, extra=None, height=None):
        e = envelope(parcel, front, values, height)
        features.append({"type": "Feature", "geometry": mapping(_to_wgs84(e["footprint"])), "properties": {
            "kind": kind, "guide_id": gid, "guide_name": name, "height_m": e["height_m"],
            "height_estimated": e["height_estimated"],
            "footprint_area_m2": round(e["footprint_area_m2"], 1),
            "max_footprint_m2": e["max_footprint_m2"] and round(e["max_footprint_m2"], 1),
            "values": values, "notes": e["notes"] + (extra or [])}})

    for gid, values in per_guide.items():
        add("guide", gid, names[gid], values, pending.get(gid))

    # combined: governing values from the classification; conflicts are listed, not resolved
    gov, flagged, height_conflict = {}, [], False
    for f in report["findings"]:
        if f["metric"] in METRICS and f["governing_value"] is not None:
            gov[f["metric"]] = f["governing_value"]
        if f["verdict"] != "متكامل":
            flagged.append(f"{f['label']}: {f['verdict']}")
        if f["metric"] in HEIGHT_METRICS and f["verdict"] == "متعارض":
            height_conflict = True
    add("combined", None, "الغلاف المجمّع (القيم الأشد، استرشادي)", gov,
        [f"بنود غير محسومة تؤثر على الغلاف: {', '.join(flagged)}"] if flagged else None,
        height=combined_height({names[g]: v for g, v in per_guide.items()}, height_conflict))

    features.append({"type": "Feature", "geometry": mapping(_to_wgs84(parcel)),
                     "properties": {"kind": "parcel", "area_m2": round(parcel.area, 1), "front_side": front}})
    counts = {"متكامل": 0, "يحتاج تفسير من الجهة المختصة": 0, "متعارض": 0}
    for f in report["findings"]:
        counts[f["verdict"]] = counts.get(f["verdict"], 0) + 1
    attrs = parcel_attributes(parcel_gdf)
    return {"type": "FeatureCollection", "features": features, "disclaimer": report["disclaimer"],
            "summary": {"verdicts": counts, "parcel_id": report["parcel_id"], "parcel": report.get("parcel"), "project_type": req.project_type.value,
                        "area_m2": round(parcel.area, 1),
                        "street_width_m": _num(req.street_width_m or attrs.get("street_width_m"))}}


@router.post("/envelope")
def envelope_endpoint(req: AnalyzeRequest):
    try:
        return build_envelopes(req)
    except ValueError as e:
        raise HTTPException(400, str(e))
