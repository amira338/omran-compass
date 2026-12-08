"""Find guides that apply to a parcel via a GIS spatial join (metric CRS EPSG:32638)."""
import geopandas as gpd
from shapely.geometry import Point

from app.core.config import settings


def load_layer(name: str) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(settings.gis_dir / name)
    return gdf.to_crs(settings.crs_metric)


def parcel_geometry(parcel_id: str | None, lon: float | None, lat: float | None) -> gpd.GeoDataFrame:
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


def zones_for_parcel(parcel: gpd.GeoDataFrame) -> list[str]:
    zones = load_layer("sample_zones.geojson")
    joined = gpd.sjoin(parcel, zones, how="inner", predicate="intersects")
    return sorted(joined["zone_id"].unique().tolist())
