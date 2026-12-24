"""Allowed building envelope (footprint + height) per guide and the combined envelope.

Footprint: the parcel shrunk edge by edge by its setback (front edge = the side facing the street,
from the parcel's `front_side` attribute; other edges use side/rear setbacks). Works on convex parcels.
Height: height_m when a guide gives it, else floors x FLOOR_HEIGHT_M (an assumption, reported).
The combined height is the lowest of the guides' own heights: one guide may limit metres and another only floors.
Coverage ratio is not geometric: it caps the footprint area and is reported next to the shape.
"""
import math

from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient

FLOOR_HEIGHT_M = 4.0  # assumption when a guide limits floors but not height
DIRS = {"N": (0, 1), "S": (0, -1), "E": (1, 0), "W": (-1, 0)}


def _edge_role(p1, p2, front: str) -> str:
    # outward normal of a CCW polygon edge is (dy, -dx)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    n = (dy, -dx)
    norm = math.hypot(*n) or 1
    n = (n[0] / norm, n[1] / norm)
    f = DIRS[front]
    dot = n[0] * f[0] + n[1] * f[1]
    if dot > 0.7:
        return "front"
    if dot < -0.7:
        return "rear"
    return "side"


def setback_footprint(parcel: Polygon, front_side: str, front: float, side: float, rear: float) -> Polygon:
    parcel = orient(parcel, 1.0)  # CCW
    coords = list(parcel.exterior.coords)
    shape = parcel
    big = 10 * max(parcel.bounds[2] - parcel.bounds[0], parcel.bounds[3] - parcel.bounds[1])
    for p1, p2 in zip(coords[:-1], coords[1:]):
        d = {"front": front, "side": side, "rear": rear}[_edge_role(p1, p2, front_side)]
        if not d:
            continue
        # inward half-plane: left side of the CCW edge, shifted inward by d
        line = LineString([p1, p2]).parallel_offset(d, "left")
        (ax, ay), (bx, by) = line.coords[0], line.coords[-1]
        ux, uy = (bx - ax), (by - ay)
        L = math.hypot(ux, uy) or 1
        ux, uy = ux / L, uy / L
        nx, ny = -uy, ux  # left normal
        half = Polygon([(ax - ux * big, ay - uy * big), (bx + ux * big, by + uy * big),
                        (bx + ux * big + nx * big, by + uy * big + ny * big),
                        (ax - ux * big + nx * big, ay - uy * big + ny * big)])
        shape = shape.intersection(half)
    return shape


def height_of(values: dict) -> tuple[float | None, str | None]:
    if values.get("height_m") is not None:
        return values["height_m"], None
    if values.get("floors") is not None:
        return values["floors"] * FLOOR_HEIGHT_M, f"الارتفاع مقدّر: {values['floors']:g} أدوار × {FLOOR_HEIGHT_M:g}م"
    return None, "الدليل لا يحدد الارتفاع أو عدد الأدوار في الجدول الموثق"


def combined_height(per_guide: dict[str, dict], conflict: bool = False) -> tuple[float | None, str | None, bool]:
    """(height, note, estimated) of the combined envelope from each guide's values (guide name -> values).
    No height when the guides' floors or heights cannot be met together: the point is referred, not resolved."""
    if conflict:
        return None, "الأدلة متعارضة في الارتفاع أو عدد الأدوار، فلم يُرسم ارتفاع مجمّع. يُحال للجهة المختصة", False
    known = [(h, v.get("height_m") is None, name) for name, v in per_guide.items()
             if (h := height_of(v)[0]) is not None]
    if not known:
        return (*height_of({}), False)
    h, estimated, name = min(known)  # at equal heights a stated one comes before an estimate
    return h, height_of(per_guide[name])[1] if estimated else None, estimated


def envelope(parcel: Polygon, front_side: str, values: dict,
             height: tuple[float | None, str | None, bool] | None = None) -> dict:
    """`height` (see combined_height) replaces the height read from `values`."""
    fp = setback_footprint(parcel, front_side, values.get("setback_front_m") or 0,
                           values.get("setback_side_m") or 0, values.get("setback_rear_m") or 0)
    h, h_note, estimated = height or (*height_of(values), values.get("height_m") is None and values.get("floors") is not None)
    notes = [n for n in [h_note] if n]
    labels = {"setback_front_m": "الأمامي", "setback_side_m": "الجانبي", "setback_rear_m": "الخلفي"}
    missing = [l for k, l in labels.items() if values.get(k) is None]
    if missing:
        notes.append(f"الارتداد {' و'.join(missing)} غير محدد في الجدول الموثق، ورُسم بصفر")
    max_fp = None
    if values.get("coverage_ratio") is not None:
        max_fp = parcel.area * values["coverage_ratio"] / 100
        notes.append(f"نسبة البناء {values['coverage_ratio']:g}% تحدد مساحة الدور الأرضي بـ {max_fp:.0f}م² "
                     f"من مساحة المنطقة القابلة للبناء {fp.area:.0f}م²")
    return {"footprint": fp, "height_m": h, "height_estimated": estimated, "footprint_area_m2": fp.area, "max_footprint_m2": max_fp, "notes": notes}
