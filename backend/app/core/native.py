"""Plain Python values from numpy / pandas ones.

GeoPandas rows hand back numpy scalars (np.int32(40), np.float64(...)); in an f-string they print as
"np.int32(40)" and they are not JSON-safe. Values are converted where they leave a GeoDataFrame.
"""
from typing import Any


def to_native(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: to_native(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return type(v)(to_native(x) for x in v)
    if v is None or type(v) in (bool, int, float, str):  # exact types: np.float64 subclasses float
        return v
    item = getattr(v, "item", None)  # numpy / pandas scalars
    if callable(item):
        try:
            return item()
        except (ValueError, TypeError):
            return v
    return v
