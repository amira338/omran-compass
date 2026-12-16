"""Guide text (RAG): search, versions, collected guides and requirement extraction."""
import hashlib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.retrieval import hybrid, store
from app.retrieval.chunking import chunk_page, clause_of, page_status, printed_page, tokens
from app.retrieval.store import GuideIndex, IndexNotBuilt
from app.retrieval.chunking import chunk_page
from app.retrieval.store import GuideIndex
from app.retrieval.versions import searchable_guides, version_info
from app.core.schemas import GuideStatus, ProjectType
from app.ingest.versioning import active_guides, load_registry
from types import SimpleNamespace
from app.ingest import extract_llm
from app.ingest.extract_rules import extract_page
from app.ingest.normalize import normalize
from app.llm import ClaudeProvider


# ----------------------------------------------------------------------
# From test_retrieval.py
# Chunking metadata, RRF, BM25 words, the page-first quote lookup and the search endpoints.
# No model is downloaded: a small deterministic fake embedder stands in for the ONNX model.
# ----------------------------------------------------------------------

client = TestClient(app)


class FakeEmbedder:
    """Bag of hashed BM25 words -> unit vector: similar words give similar vectors, no download."""
    name = "fake"

    def _vec(self, text):
        v = np.zeros(64, np.float32)
        for w in tokens(text):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        n = np.linalg.norm(v)
        return v / n if n else v + 1 / 8

    def embed_queries(self, texts):
        return np.array([self._vec(t) for t in texts])

    embed_passages = embed_queries


MOMAH_PAGE = """21
اشتراطات إنشاء المباني السكنية
٢-٤ العمائر السكنية/ السكنية التجارية:
١. نسبة البناء بالدور الارضي لا تزيد عن ٦٥٪ من مساحة قطعة الارض.
٤. الارتداد الأمامي خمس عرض الشارع، ولا يقل عن (٣م)، والارتداد من المجاورين لا يقل عن (٣م) للمباني أكثر من خمس أدوار، و (٢م) للمباني خمس أدوار فأقل.
٦. توفير عدد (١,٥) موقف سيارة داخل حدود الملكية لكل وحدة سكنية (شقة).
٢-٥ المباني التجارية:
١. توفير موقف سيارة لكل ٤٥م٢ من مساحة المحلات التجارية.
"""
WADI_PAGE = """الكود العمراني لمنطقة وادي حنيفة | رقم الصفحة 9
ارتداد أمامي 6 متر ارتداد خلفي 2 متر ارتداد جانبي 2 متر
يجب الالتزام بالاشتراطات والضوابط التالية: عدد الأدوار المسموح بها دوران وملاحق علوية بنسبة 50%.
"""


# --- chunking ----------------------------------------------------------------------------------

def test_chunks_follow_clause_headings_and_keep_metadata():
    chunks = chunk_page(MOMAH_PAGE, guide_id="MOMAH-RES-2024", version="2024", page=22, url="https://x/g.pdf")
    clauses = [c.clause for c in chunks]
    assert "البند 2-4" in clauses and "البند 2-5" in clauses
    setback = next(c for c in chunks if "المجاورين" in c.text)
    assert setback.clause == "البند 2-4" and setback.page == 22 and setback.printed_page == 21
    assert "65%" in setback.text or "65 %" in setback.text  # Arabic-Indic digits folded
    meta = setback.metadata()
    assert meta["guide_id"] == "MOMAH-RES-2024" and meta["url"] == "https://x/g.pdf" and None not in meta.values()
    assert len({c.id for c in chunks}) == len(chunks)


def test_printed_page_and_headings():
    assert printed_page(WADI_PAGE, 9) == 9
    assert printed_page("12\nنص", 40) is None  # too far from the PDF index to be a page number
    assert clause_of("المادة الثالثة: الارتدادات") == "المادة الثالثة"
    assert clause_of("2-4 العمائر السكنية") == "البند 2-4"
    assert clause_of("ارتداد أمامي 6 متر") is None


def test_long_page_without_headings_is_windowed_with_overlap():
    text = " ".join(f"جملة رقم {i} عن الارتدادات ونسبة البناء." for i in range(120))
    chunks = chunk_page(text, guide_id="G", version="1", page=1)
    assert len(chunks) > 3 and all(len(c.text) <= 800 for c in chunks)
    assert all(c.clause is None for c in chunks)
    assert chunks[0].text[-60:].split()[-1] in chunks[1].text  # overlap


def test_empty_and_garbled_pages_are_reported():
    assert page_status("  \n 12 \n") == "empty" and chunk_page(" \n", guide_id="G", version="1", page=3) == []
    garbled = " ".join(["طا حالة الب ناء ع ه الصامت م جلة واحدة"] * 20)
    assert page_status(garbled) == "garbled"
    assert chunk_page(garbled, guide_id="G", version="1", page=4)[0].text_quality == "garbled"


def test_tokens_unify_arabic_forms():
    assert tokens("الارتداد الأمامي") == tokens("ارتداد امامي")
    assert "65" in tokens("لا تزيد عن ٦٥٪") and "في" not in tokens("في الدور")


# --- fusion ------------------------------------------------------------------------------------

def test_rrf():
    fused = hybrid.rrf([["a", "b", "c"], ["c", "a", "d"]])
    assert [d for d, _ in fused] == ["a", "c", "b", "d"]
    assert fused[0][1] == pytest.approx(1 / 61 + 1 / 62)


# --- index, quote and search (temporary Chroma, fake embeddings) -------------------------------

@pytest.fixture(scope="module")
def index(tmp_path_factory):
    idx = GuideIndex(tmp_path_factory.mktemp("chroma"), "fake")
    emb = FakeEmbedder()
    chunks = (chunk_page(MOMAH_PAGE, guide_id="MOMAH-RES-2024", version="2024", page=22, url="https://m/r.pdf")
              + chunk_page(WADI_PAGE, guide_id="RCRC-T5.2-v2.0", version="2.0", page=9, url="https://r/t52.pdf"))
    idx.add(chunks, emb.embed_passages([c.text for c in chunks]))
    return idx


def test_quote_takes_the_exact_page_and_the_best_chunk(index):
    q = hybrid.quote("MOMAH-RES-2024", 22, "الارتداد من المجاورين", index=index, embedder=FakeEmbedder())
    assert q["method"] == "page" and q["page"] == 22 and "المجاورين" in q["text"] and q["clause"] == "البند 2-4"
    q2 = hybrid.quote("MOMAH-RES-2024", 22, "موقف سيارة لكل 45م2 المحلات التجارية", index=index, embedder=FakeEmbedder())
    assert q2["clause"] == "البند 2-5"


def test_quote_falls_back_to_search_within_the_same_guide(index):
    q = hybrid.quote("RCRC-T5.2-v2.0", 30, "عدد الأدوار المسموح", index=index, embedder=FakeEmbedder())
    assert q["method"] == "search" and q["guide_id"] == "RCRC-T5.2-v2.0" and q["page"] == 9
    assert hybrid.quote("NO-SUCH-GUIDE", 1, "ارتداد", index=index, embedder=FakeEmbedder()) is None


def test_search_filters_by_guide_and_ranks_with_both_rankers(index):
    hits = hybrid.search("ارتداد جانبي 2 متر", index=index, embedder=FakeEmbedder())
    assert hits and {"score", "bm25_rank", "dense_rank", "page", "guide_id"} <= set(hits[0])
    only = hybrid.search("ارتداد", ["MOMAH-RES-2024"], index=index, embedder=FakeEmbedder())
    assert only and {h["guide_id"] for h in only} == {"MOMAH-RES-2024"}


@pytest.fixture
def api_index(index, monkeypatch):
    import app.api.retrieval_route as route
    import app.retrieval.embedder as embedder
    monkeypatch.setattr(route, "get_index", lambda: index)
    monkeypatch.setattr(embedder, "get_embedder", lambda: FakeEmbedder())
    return index


def test_search_endpoint(api_index):
    r = client.get("/api/search", params={"q": "نسبة البناء بالدور الأرضي", "k": 3})
    assert r.status_code == 200, r.text
    top = r.json()["results"][0]
    assert top["guide_id"] == "MOMAH-RES-2024" and top["pdf_url"] == "https://m/r.pdf#page=22"
    assert top["guide_name"] and len(top["snippet"]) <= 425
    assert client.get("/api/search", params={"q": "  "}).status_code == 422


def test_quote_endpoint(api_index):
    r = client.get("/api/sources/quote", params={"guide": "MOMAH-RES-2024", "page": 22, "q": "موقف لكل وحدة سكنية"})
    assert r.status_code == 200
    b = r.json()
    assert b["method"] == "page" and "1.5" in b["text"].replace(",", ".") and b["printed_page"] == 21
    assert client.get("/api/sources/quote", params={"guide": "X", "page": 1}).status_code == 404


def test_index_not_built_is_503(monkeypatch):
    import app.api.retrieval_route as route

    def missing():
        raise IndexNotBuilt("فهرس نصوص الأدلة غير مبني بعد")
    monkeypatch.setattr(route, "get_index", missing)
    r = client.get("/api/search", params={"q": "ارتداد"})
    assert r.status_code == 503 and "غير مبني" in r.json()["detail"]


def test_collection_name_depends_on_the_model():
    assert store.collection_name("intfloat/multilingual-e5-small") != store.collection_name("BAAI/bge-m3")


# ----------------------------------------------------------------------
# From test_versions_retrieval.py
# Version-aware retrieval: superseded versions are left out of search by default, except those
# the rule engine still uses; versions=all brings them back with their flags.
# ----------------------------------------------------------------------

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


# ----------------------------------------------------------------------
# From test_collected_guides.py
# Collected (not yet extracted) guides are registered but never used in the analysis.
# ----------------------------------------------------------------------

client = TestClient(app)


def test_collected_guides_are_not_active():
    collected = {g.guide_id for g in load_registry() if g.status != GuideStatus.verified}
    for pt in ProjectType:
        ids = {g.guide_id for g in active_guides(["Z-RIYADH", "Z-WH-T5.2", "Z-WH-T4.1"], pt)}
        assert not ids & collected


def test_newer_unextracted_version_is_reported_not_used():
    rep = client.post("/api/analyze", json={"parcel_id": "P-001", "project_type": "residential"}).json()
    ids = {g["guide_id"] for g in rep["guides"]}
    assert "RCRC-T5.2-v2.0" in ids  # still the verified version
    if any(g.guide_id == "RCRC-WH-T5.2-2024" for g in load_registry()):
        assert any(n["newer_id"] == "RCRC-WH-T5.2-2024" for n in rep["newer_versions"])


# ----------------------------------------------------------------------
# From test_extraction.py
# ----------------------------------------------------------------------

def test_normalize_fixes_known_defects():
    assert normalize("االرتداد") == "الارتداد"
    assert normalize("اإلصدار") == "الإصدار"
    assert normalize("املركزي") == "المركزي"
    assert normalize("متر6") == "متر 6"
    assert normalize("نسبة ٦٥٪") == "نسبة 65%"


def test_rules_extractor_finds_setback_with_page():
    cands = extract_page("ارتداد أمامي\n6 متر كحد أدنى", page=9)
    assert {"metric": "setback_front_m", "value": 6.0, "operator": ">=", "page": 9} \
        .items() <= cands[0].items()


def test_llm_extractor_maps_structured_output():
    req = extract_llm.ExtractedRequirement(metric="coverage_ratio", value=60, operator="<=",
                                           condition="بدون فناء", building_type=None,
                                           article="ضوابط نسبة تغطية الأرض", printed_page=9, quote="60% حد أقصى")
    calls = {}

    class FakeMessages:
        def parse(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="end_turn", parsed_output=extract_llm.PageExtraction(requirements=[req]))

    provider = ClaudeProvider(client=SimpleNamespace(messages=FakeMessages()))
    out = extract_llm.extract_page(provider, b"png", "نص", page=9)
    assert out[0]["value"] == 60 and out[0]["page"] == 9 and out[0]["method"] == "llm"
    assert calls["model"] == "claude-opus-5-5" and calls["output_format"] is extract_llm.PageExtraction
    content = calls["messages"][0]["content"]
    assert [c["type"] for c in content] == ["image", "text"] and calls["system"] == extract_llm.SYSTEM
