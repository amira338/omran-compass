"""Fetch Riyadh district (حي) boundaries from OpenStreetMap and save them as GeoJSON.

Data © OpenStreetMap contributors, licensed under ODbL 1.0 (https://www.openstreetmap.org/copyright).
Run once:  python -m scripts.fetch_osm_districts
"""
import json
import sys
import urllib.parse
import urllib.request

from shapely.geometry import LineString, MultiPolygon, mapping
from shapely.ops import linemerge, polygonize, unary_union

from app.core.config import settings

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
# Riyadh city area (admin_level 10 = district / حي)
QUERY = """[out:json][timeout:180];
relation["boundary"="administrative"]["admin_level"="10"](24.40,46.40,25.10,47.10);
out geom;"""
OUT = settings.gis_dir / "osm" / "riyadh_districts.geojson"


def fetch() -> dict:
    data = urllib.parse.urlencode({"data": QUERY}).encode()
    last = None
    for ep in ENDPOINTS:
        try:
            req = urllib.request.Request(ep, data=data, headers={"User-Agent": "omran-compass/0.1 (district boundaries)"})
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read())
        except Exception as e:  # busy public servers: try the next mirror
            last = e
            print(f"{ep} failed: {e}", file=sys.stderr)
    raise RuntimeError(f"all Overpass endpoints failed: {last}")


def relation_polygon(rel: dict):
    lines = [LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
             for m in rel.get("members", []) if m.get("type") == "way" and m.get("role") in ("outer", "")
             and len(m.get("geometry", [])) >= 2]
    polys = list(polygonize(linemerge(lines)))
    if not polys:
        return None
    geom = unary_union(polys)
    return geom if geom.is_valid else geom.buffer(0)


def main():
    raw = fetch()
    feats = []
    for rel in raw["elements"]:
        geom = relation_polygon(rel)
        if geom is None or geom.is_empty:
            continue
        t = rel.get("tags", {})
        if isinstance(geom, MultiPolygon) and len(geom.geoms) == 1:
            geom = geom.geoms[0]
        feats.append({"type": "Feature", "geometry": mapping(geom.simplify(0.00002, preserve_topology=True)),
                      "properties": {"district_id": f"osm-r{rel['id']}", "name": t.get("name"),
                                     "name_en": t.get("name:en"), "osm_relation": rel["id"]}})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection",
                               "attribution": "© OpenStreetMap contributors, ODbL 1.0",
                               "features": feats}, ensure_ascii=False), encoding="utf-8")
    print(f"saved {len(feats)} districts (of {len(raw['elements'])} relations) to {OUT}")


if __name__ == "__main__":
    main()
