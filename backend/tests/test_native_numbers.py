"""GeoPandas values reach the report as plain numbers: no "np.int32(40)" in the audit trail or the JSON."""
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.native import to_native
from app.main import app

client = TestClient(app)


def test_to_native():
    v = to_native({"a": np.int32(40), "b": [np.float64(1.5), (np.bool_(True),)], "c": "x", "d": None})
    assert v == {"a": 40, "b": [1.5, (True,)], "c": "x", "d": None}
    assert type(v["a"]) is int and type(v["b"][0]) is float and type(v["b"][1][0]) is bool


@pytest.mark.parametrize("body", [{"parcel_id": "P-001", "project_type": "residential"},
                                  {"parcel_id": "P-002", "project_type": "residential"},
                                  {"parcel_id": "P-003", "project_type": "mixed"}])
def test_analyze_has_no_numpy_reprs(body):
    r = client.post("/api/analyze", json=body)
    assert r.status_code == 200, r.text
    text = json.dumps(r.json(), ensure_ascii=False)
    assert "np." not in text and "numpy" not in text
    audit = " ".join(map(str, r.json().get("audit_trail") or r.json().get("audit") or []))
    assert "np." not in audit
