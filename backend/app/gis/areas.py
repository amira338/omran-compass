"""Special areas that have their own code but no official map layer (data/gis/declared_areas.json).

The platform cannot tell from the map that a parcel lies in one of them, so the user may say it. The result then
rests on what the user said, and says so. Nothing is stored.
"""
import json
from functools import lru_cache

from app.core.config import settings


@lru_cache(maxsize=1)
def declared_areas() -> tuple[dict, ...]:
    path = settings.gis_dir / "declared_areas.json"
    return tuple(json.loads(path.read_text(encoding="utf-8"))["areas"]) if path.exists() else ()


def declared_area(code: str | None) -> dict | None:
    if not code:
        return None
    a = next((a for a in declared_areas() if a["zone_id"] == code), None)
    if a is None:
        raise ValueError("المنطقة المختارة غير معروفة")
    return {**a, "note": f"المنطقة «{a['name']}» حسب اختيارك، ولا توجد لها طبقة خرائط رسمية متاحة. تأكد منها من الجهة المختصة."}


def with_declared_area(info: dict, code: str | None) -> tuple[dict, str | None]:
    """The parcel facts plus the declared area as one more zone, and the note to show with the result."""
    a = declared_area(code)
    if a is None:
        return info, None
    zone = {"zone_id": a["zone_id"], "name": a["name"], "data_quality": "declared", "guides": [],
            "overlap_m2": info["area_m2"], "overlap_pct": 100.0}
    return {**info, "zones": [z for z in info["zones"] if z["zone_id"] != a["zone_id"]] + [zone]}, a["note"]
