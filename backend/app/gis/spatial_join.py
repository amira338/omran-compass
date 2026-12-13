"""Find guides that apply to a parcel via a GIS spatial join (metric CRS EPSG:32638)."""
from functools import lru_cache

import geopandas as gpd
from shapely.geometry import Point, shape


from app.core.config import settings


def load_layer(name: str) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(settings.gis_dir / name)
    return gdf.to_crs(settings.crs_metric)


# Riyadh city bounding box (lon/lat): drawn parcels outside it are rejected
RIYADH_BBOX = (46.40, 24.40, 47.10, 25.10)
MIN_AREA_M2, MAX_AREA_M2 = 50, 200_000


def drawn_parcel(geojson: dict, front_side: str | None) -> gpd.GeoDataFrame:
    """Validate a user-drawn polygon. It is used for this request only and never stored."""
    try:
        geom = shape(geojson)
    except Exception as e:
        raise ValueError(f"شكل القطعة غير صالح: {e}")
    if geom.geom_type != "Polygon" or not geom.is_valid:
        raise ValueError("شكل القطعة غير صالح: يجب أن تكون مضلعاً مغلقاً لا تتقاطع أضلاعه")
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
    attrs = {k: row[k] for k in parcel.columns if k != "geometry"}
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
