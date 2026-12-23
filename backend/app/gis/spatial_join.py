"""Find guides that apply to a parcel via a GIS spatial join (metric CRS EPSG:32638)."""
from functools import lru_cache

import geopandas as gpd
from shapely.geometry import Point, shape


from app.core.config import settings
from app.core.native import to_native


def load_layer(name: str) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(settings.gis_dir / name)
    return gdf.to_crs(settings.crs_metric)


# Riyadh city bounding box (lon/lat): drawn parcels outside it are rejected
RIYADH_BBOX = (46.40, 24.40, 47.10, 25.10)
MIN_AREA_M2, MAX_AREA_M2 = 20, 1_000_000  # 20 m² up to 1 km²


def drawn_parcel(geojson: dict, front_side: str | None) -> gpd.GeoDataFrame:
    """Validate a user-drawn polygon. It is used for this request only and never stored."""
    try:
        geom = shape(geojson)
    except Exception as e:
        raise ValueError(f"شكل القطعة غير صالح: {e}")
    if geom.geom_type != "Polygon":
        raise ValueError("شكل القطعة غير صالح: يجب أن تكون مضلعاً واحداً مغلقاً")
    if not geom.is_valid:
        raise ValueError("شكل القطعة غير صالح: أضلاع القطعة تتقاطع مع بعضها، أعد رسمها بترتيب الأركان حولها")
    x0, y0, x1, y1 = geom.bounds
    bx0, by0, bx1, by1 = RIYADH_BBOX
    if x0 < bx0 or x1 > bx1 or y0 < by0 or y1 > by1:
        raise ValueError("القطعة خارج نطاق مدينة الرياض المدعوم")
    gdf = gpd.GeoDataFrame({"parcel_id": ["drawn"], "front_side": [front_side or "S"], "source": ["user_drawn"]},
                           geometry=[geom], crs="EPSG:4326").to_crs(settings.crs_metric)
    area = gdf.geometry.iloc[0].area
    if not MIN_AREA_M2 <= area <= MAX_AREA_M2:
        raise ValueError(f"مساحة القطعة {area:,.0f} م² خارج المدى المقبول ({MIN_AREA_M2}–{MAX_AREA_M2:,} م²)")
    return gdf


def parcel_geometry(parcel_id: str | None, lon: float | None, lat: float | None,
                    geojson: dict | None = None, front_side: str | None = None) -> gpd.GeoDataFrame:
    if geojson:
        return drawn_parcel(geojson, front_side)
    if parcel_id:
        parcels = load_layer("sample_parcels.geojson")
        hit = parcels[parcels["parcel_id"] == parcel_id]
        if hit.empty:
            raise ValueError(f"parcel not found: {parcel_id}")
        return hit
    if lon is None or lat is None:
        raise ValueError("parcel_id or lon/lat required")
    pt = gpd.GeoDataFrame({"parcel_id": ["point"]}, geometry=[Point(lon, lat)], crs="EPSG:4326")
    return pt.to_crs(settings.crs_metric)


def parcel_attributes(parcel: gpd.GeoDataFrame) -> dict:
    row = parcel.iloc[0]
    attrs = {k: to_native(row[k]) for k in parcel.columns if k != "geometry"}  # no np.int32 in audit text
    attrs["area_m2"] = float(parcel.geometry.iloc[0].area)
    return attrs


@lru_cache(maxsize=1)
def districts() -> gpd.GeoDataFrame:
    """Riyadh districts from OpenStreetMap (© OpenStreetMap contributors, ODbL)."""
    path = settings.gis_dir / "osm" / "riyadh_districts.geojson"
    return gpd.read_file(path).to_crs(settings.crs_metric) if path.exists() else gpd.GeoDataFrame()


def district_for_parcel(parcel: gpd.GeoDataFrame) -> dict | None:
    d = districts()
    if d.empty:
        return None
    c = parcel.geometry.iloc[0].representative_point()
    hit = d[d.contains(c)]
    if hit.empty:
        return None
    row = hit.iloc[0]
    en = row.get("name_en")
    return {"name": row["name"], "name_en": en if isinstance(en, str) else None, "source": "OpenStreetMap"}


def approximate_zones(zone_ids: list[str]) -> list[str]:
    """Zones whose boundary in this demo is hand-drawn (not an official layer)."""
    zones = load_layer("sample_zones.geojson")
    if "boundary" not in zones.columns:
        return []
    hit = zones[zones["zone_id"].isin(zone_ids) & (zones["boundary"] == "approximate")]
    return hit["name"].tolist()


def zones_for_parcel(parcel: gpd.GeoDataFrame) -> list[str]:
    zones = load_layer("sample_zones.geojson")
    joined = gpd.sjoin(parcel, zones, how="inner", predicate="intersects")
    return sorted(joined["zone_id"].unique().tolist())


# --- parcel information: area, district and every zone the parcel touches --------------------------

BOUNDARY_TOLERANCE_PCT = 0.1  # a zone covering less than 99.9 % of the parcel splits it


def _zone_guides(zone_id: str, boundary: str | None) -> list[dict]:
    """Latest verified version of each guide that applies to this zone (any project type).
    Guides of one activity (schools, warehouses, ...) are left out: they apply to the project, not to the place.
    The city zone carries the city-wide guides (those with no zone of their own)."""
    from app.ingest.versioning import load_registry
    from app.core.schemas import GuideStatus
    guides = [g for g in load_registry() if g.status == GuideStatus.verified]
    superseded = {g.supersedes for g in guides if g.supersedes}
    hit = [g for g in guides if g.guide_id not in superseded and not g.activities
           and (zone_id in g.zone_ids if boundary != "city" else not g.zone_ids)]
    return [{"guide_id": g.guide_id, "name": g.short_name or g.name, "version": g.version,
             "effective_date": g.effective_date.isoformat() if g.effective_date else None} for g in hit]


def parcel_info(geojson: dict) -> dict:
    """Spatial facts about a drawn parcel, computed in EPSG:32638 (metres). Nothing is stored."""
    parcel = drawn_parcel(geojson, None)
    geom = parcel.geometry.iloc[0]
    area = geom.area
    zones = load_layer("sample_zones.geojson")
    out_zones = []
    for _, z in zones[zones.intersects(geom)].iterrows():
        overlap = geom.intersection(z.geometry).area
        if overlap <= 0:  # touching an edge only
            continue
        pct = 100 * overlap / area
        out_zones.append({
            "zone_id": z["zone_id"], "name": z["name"],
            "data_quality": z.get("data_quality") or "unknown",
            "guides": _zone_guides(z["zone_id"], z.get("boundary")),
            "overlap_m2": round(overlap, 1), "overlap_pct": round(min(pct, 100.0), 1),
        })
    out_zones.sort(key=lambda z: -z["overlap_pct"])
    centroid = gpd.GeoSeries([geom.centroid], crs=settings.crs_metric).to_crs("EPSG:4326").iloc[0]
    return to_native({
        "area_m2": round(area, 1),
        "perimeter_m": round(geom.length, 1),
        "centroid": [round(centroid.x, 6), round(centroid.y, 6)],
        "district": district_for_parcel(parcel),
        "zones": out_zones,
        "on_boundary": any(z["overlap_pct"] < 100 - BOUNDARY_TOLERANCE_PCT for z in out_zones),
    })
