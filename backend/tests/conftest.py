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
