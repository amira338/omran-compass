"""Version-aware retrieval: superseded versions are left out of search by default, except those
the rule engine still uses; versions=all brings them back with their flags."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.retrieval.chunking import chunk_page
from app.retrieval.store import GuideIndex
from app.retrieval.versions import searchable_guides, version_info
from tests.test_retrieval import WADI_PAGE, FakeEmbedder

client = TestClient(app)


def test_version_info_from_the_registry():
    info = version_info()
    # T5.2 v2.0 has a newer collected version (2.3), but stays in use until that one is verified
    assert info["RCRC-T5.2-v2.0"] == {"status": "verified", "superseded": True, "in_use": True}
    # T5.2 v1.0 is replaced by the verified v2.0: superseded and not in use
    assert info["RCRC-T5.2-v1.0"]["superseded"] and not info["RCRC-T5.2-v1.0"]["in_use"]
    assert info["MOMAH-RES-2024"]["in_use"]
    cur = searchable_guides(info)
    assert "RCRC-T5.2-v1.0" not in cur and {"MOMAH-RES-2024", "RCRC-T5.2-v2.0"} <= set(cur)


@pytest.fixture
def two_versions(tmp_path, monkeypatch):
    idx = GuideIndex(tmp_path, "fake")
    emb = FakeEmbedder()
    chunks = (chunk_page(WADI_PAGE, guide_id="RCRC-T5.2-v2.0", version="2.0", page=9, url="https://r/v2.pdf")
              + chunk_page(WADI_PAGE, guide_id="RCRC-T5.2-v1.0", version="1.0", page=9, url="https://r/v1.pdf"))
    idx.add(chunks, emb.embed_passages([c.text for c in chunks]))
    import app.api.retrieval_route as route
    import app.retrieval.embedder as embedder
    monkeypatch.setattr(route, "get_index", lambda: idx)
    monkeypatch.setattr(embedder, "get_embedder", lambda: FakeEmbedder())
    return idx


def test_search_leaves_out_superseded_versions_by_default(two_versions):
    r = client.get("/api/search", params={"q": "ارتداد أمامي 6 متر", "k": 10}).json()
    assert r["versions"] == "current"
    assert {h["guide_id"] for h in r["results"]} == {"RCRC-T5.2-v2.0"}
    assert all(h["in_use"] and h["superseded"] for h in r["results"])  # older, but still in use

    allv = client.get("/api/search", params={"q": "ارتداد أمامي 6 متر", "k": 10, "versions": "all"}).json()
    old = [h for h in allv["results"] if h["guide_id"] == "RCRC-T5.2-v1.0"]
    assert old and old[0]["superseded"] and not old[0]["in_use"]
    # a guide named explicitly is searched whatever its version state
    named = client.get("/api/search", params={"q": "ارتداد", "guide": "RCRC-T5.2-v1.0"}).json()
    assert {h["guide_id"] for h in named["results"]} == {"RCRC-T5.2-v1.0"}
    assert client.get("/api/search", params={"q": "ارتداد", "versions": "old"}).status_code == 422


def test_quote_carries_the_version_flags(two_versions):
    b = client.get("/api/sources/quote", params={"guide": "RCRC-T5.2-v1.0", "page": 9}).json()
    assert b["superseded"] is True and b["in_use"] is False and b["status"]


def test_version_fields_are_written_to_metadata_without_reembedding(two_versions):
    changed = two_versions.set_version_fields(version_info())
    assert changed == two_versions.count()
    _, _, metas = two_versions.all()
    by = {m["guide_id"]: m for m in metas}
    assert by["RCRC-T5.2-v1.0"]["superseded"] is True and by["RCRC-T5.2-v1.0"]["in_use"] is False
    assert by["RCRC-T5.2-v2.0"]["status"] == "verified"
    assert two_versions.set_version_fields(version_info()) == 0  # already up to date
    # metadata filter works in the index itself
    ids, _, _ = two_versions.get({"in_use": True})
    assert ids and all(i.startswith("RCRC-T5.2-v2.0") for i in ids)
