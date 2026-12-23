import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_llm_usage():
    """Each test starts with an empty explanation cache and usage meter (both live in process memory)."""
    from app.llm.usage import explanation_cache, meter
    explanation_cache.clear()
    meter.reset()
    yield


@pytest.fixture
def newest_t52_not_extracted(tmp_path, monkeypatch):
    """The registry as it is while the newest T5.2 guide is only collected: the older version is the verified one."""
    import json

    from app.core.config import settings
    src = settings.guides_registry
    data = json.loads(src.read_text(encoding="utf-8"))
    for g in data:
        if g["guide_id"] == "RCRC-WH-T5.2-2024":
            g["status"] = "collected"
    (tmp_path / "registry.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "activities.json").write_bytes((src.parent / "activities.json").read_bytes())
    monkeypatch.setattr(settings, "guides_registry", tmp_path / "registry.json")
