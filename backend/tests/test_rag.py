"""Guide text (RAG): search, versions, collected guides and requirement extraction."""
import hashlib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.rag import hybrid, store
from app.rag.chunking import chunk_page, clause_of, page_status, printed_page, tokens
from app.rag.store import GuideIndex, IndexNotBuilt
from app.rag.chunking import chunk_page
from app.rag.store import GuideIndex
from app.rag.versions import searchable_guides, version_info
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
    assert tokens("وين المحل؟") == tokens("وين المحل") and tokens("أولاً، ثانياً؛") == tokens("أولاً ثانياً")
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
              + chunk_page(WADI_PAGE, guide_id="RCRC-WH-T5.2-2024", version="2.3 (2024)", page=9, url="https://r/t52.pdf"))
    idx.add(chunks, emb.embed_passages([c.text for c in chunks]))
    return idx


def test_quote_takes_the_exact_page_and_the_best_chunk(index):
    q = hybrid.quote("MOMAH-RES-2024", 22, "الارتداد من المجاورين", index=index, embedder=FakeEmbedder())
    assert q["method"] == "page" and q["page"] == 22 and "المجاورين" in q["text"] and q["clause"] == "البند 2-4"
    q2 = hybrid.quote("MOMAH-RES-2024", 22, "موقف سيارة لكل 45م2 المحلات التجارية", index=index, embedder=FakeEmbedder())
    assert q2["clause"] == "البند 2-5"


def test_quote_falls_back_to_search_within_the_same_guide(index):
    q = hybrid.quote("RCRC-WH-T5.2-2024", 30, "عدد الأدوار المسموح", index=index, embedder=FakeEmbedder())
    assert q["method"] == "search" and q["guide_id"] == "RCRC-WH-T5.2-2024" and q["page"] == 9
    assert hybrid.quote("NO-SUCH-GUIDE", 1, "ارتداد", index=index, embedder=FakeEmbedder()) is None


def test_search_filters_by_guide_and_ranks_with_both_rankers(index):
    hits = hybrid.search("ارتداد جانبي 2 متر", index=index, embedder=FakeEmbedder())
    assert hits and {"score", "bm25_rank", "dense_rank", "page", "guide_id"} <= set(hits[0])
    only = hybrid.search("ارتداد", ["MOMAH-RES-2024"], index=index, embedder=FakeEmbedder())
    assert only and {h["guide_id"] for h in only} == {"MOMAH-RES-2024"}


@pytest.fixture
def api_index(index, monkeypatch):
    import app.api.rag_route as route
    import app.rag.embedder as embedder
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
    import app.api.rag_route as route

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
    assert info["RCRC-WH-T5.2-2024"] == {"status": "verified", "superseded": False, "in_use": True}
    # T5.2 v2.0 is replaced by the verified v2.3: superseded and not in use
    assert info["RCRC-T5.2-v2.0"]["superseded"] and not info["RCRC-T5.2-v2.0"]["in_use"]
    assert info["MOMAH-RES-2024"]["in_use"]
    cur = searchable_guides(info)
    assert "RCRC-T5.2-v2.0" not in cur and {"MOMAH-RES-2024", "RCRC-WH-T5.2-2024"} <= set(cur)


@pytest.fixture
def two_versions(tmp_path, monkeypatch):
    idx = GuideIndex(tmp_path, "fake")
    emb = FakeEmbedder()
    chunks = (chunk_page(WADI_PAGE, guide_id="RCRC-WH-T5.2-2024", version="2.3 (2024)", page=9, url="https://r/v2.pdf")
              + chunk_page(WADI_PAGE, guide_id="RCRC-T5.2-v2.0", version="2.0", page=9, url="https://r/v1.pdf"))
    idx.add(chunks, emb.embed_passages([c.text for c in chunks]))
    import app.api.rag_route as route
    import app.rag.embedder as embedder
    monkeypatch.setattr(route, "get_index", lambda: idx)
    monkeypatch.setattr(embedder, "get_embedder", lambda: FakeEmbedder())
    return idx


def test_search_leaves_out_superseded_versions_by_default(two_versions, monkeypatch):
    monkeypatch.setattr(hybrid, "TABLES", False)  # the text index alone
    r = client.get("/api/search", params={"q": "ارتداد أمامي 6 متر", "k": 10}).json()
    assert r["versions"] == "current"
    assert {h["guide_id"] for h in r["results"]} == {"RCRC-WH-T5.2-2024"}
    assert all(h["in_use"] and not h["superseded"] for h in r["results"])

    allv = client.get("/api/search", params={"q": "ارتداد أمامي 6 متر", "k": 10, "versions": "all"}).json()
    old = [h for h in allv["results"] if h["guide_id"] == "RCRC-T5.2-v2.0"]
    assert old and old[0]["superseded"] and not old[0]["in_use"]
    # a guide named explicitly is searched whatever its version state
    named = client.get("/api/search", params={"q": "ارتداد", "guide": "RCRC-T5.2-v2.0"}).json()
    assert {h["guide_id"] for h in named["results"]} == {"RCRC-T5.2-v2.0"}
    assert client.get("/api/search", params={"q": "ارتداد", "versions": "old"}).status_code == 422


def test_quote_carries_the_version_flags(two_versions):
    b = client.get("/api/sources/quote", params={"guide": "RCRC-T5.2-v2.0", "page": 9}).json()
    assert b["superseded"] is True and b["in_use"] is False and b["status"]


def test_version_fields_are_written_to_metadata_without_reembedding(two_versions):
    changed = two_versions.set_version_fields(version_info())
    assert changed == two_versions.count()
    _, _, metas = two_versions.all()
    by = {m["guide_id"]: m for m in metas}
    assert by["RCRC-T5.2-v2.0"]["superseded"] is True and by["RCRC-T5.2-v2.0"]["in_use"] is False
    assert by["RCRC-WH-T5.2-2024"]["status"] == "verified"
    assert two_versions.set_version_fields(version_info()) == 0  # already up to date
    # metadata filter works in the index itself
    ids, _, _ = two_versions.get({"in_use": True})
    assert ids and all(i.startswith("RCRC-WH-T5.2-2024") for i in ids)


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


def test_newer_unextracted_version_is_reported_not_used(newest_t52_not_extracted):
    rep = client.post("/api/analyze", json={"parcel_id": "P-001", "project_type": "residential"}).json()
    ids = {g["guide_id"] for g in rep["guides"]}
    assert "RCRC-T5.2-v2.0" in ids and "RCRC-WH-T5.2-2024" not in ids  # the verified version stays in use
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


def test_every_app_import_resolves_including_lazy_ones():
    """Regression: /api/search imports app.rag.hybrid inside the function. When app/retrieval was renamed to
    app/rag, a lazy `from app.retrieval...` import would only fail at search time (HTTP 500), not at startup.
    Every `from app.x import y` anywhere in app/, scripts/ and eval/, top-level or inside a function, must resolve."""
    import ast
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    broken = []
    for folder in ("app", "scripts", "eval"):
        for py in (root / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and (node.module or "").startswith("app"):
                    if importlib.util.find_spec(node.module) is None:
                        broken.append(f"{py.relative_to(root)}:{node.lineno} {node.module}")
    assert not broken, broken


def test_search_endpoint_answers_without_server_error():
    client = TestClient(app)
    r = client.get("/api/search", params={"q": "الارتدادات", "k": 3})
    assert r.status_code in (200, 503), r.text  # 503 only when the index was never built
    if r.status_code == 200:
        assert r.json()["results"], "search for الارتدادات should find guide text"


def test_snippet_drops_table_of_contents_dot_leaders():
    from app.api.rag_route import _clean
    assert _clean("�" * 40 + ")الإرتدادات (عام\n.1.\n5") == "… )الإرتدادات (عام\n.1.\n5"
    assert _clean("الارتداد ........ 12") == "الارتداد … 12"
    assert _clean("المادة 3.1.2 الارتداد") == "المادة 3.1.2 الارتداد"


def test_table_of_contents_chunks_are_recognised():
    from app.rag.chunking import is_toc
    sbd_toc = "�" * 60 + ")الإرتدادات (عام\n.1.\n5\n" + "�" * 40 + "نسبة التغطية\n6\n" + "�" * 40 + "المواقف\n7"
    assert is_toc(sbd_toc)
    assert is_toc("المحتويات\nالمقدمة 3\nالارتدادات 12\nالمواقف 18\nالأدوار 21")
    assert is_toc("الارتدادات ........ 12\nالمواقف ........ 18\nالأدوار ........ 21")
    assert not is_toc(MOMAH_PAGE) and not is_toc(WADI_PAGE)
    assert not is_toc("البند 2-4 الارتداد من المجاورين 2 متر بحد أدنى، ونسبة البناء 60%.")


def test_search_ranks_table_of_contents_after_the_text_itself(tmp_path, monkeypatch):
    monkeypatch.setattr(hybrid, "TABLES", False)  # the text index alone
    idx = GuideIndex(tmp_path / "chroma", "fake")
    toc = chunk_page("المحتويات\n" + "\n".join(f"الارتدادات الجانبية ........ {p}" for p in (5, 9, 14, 20)),
                     guide_id="TOC-GUIDE", version="1", page=2)
    body = chunk_page("البند 3-1 الارتدادات الجانبية لا تقل عن مترين من حدود قطعة الأرض المجاورة في جميع الأحوال.",
                      guide_id="BODY-GUIDE", version="1", page=9)
    chunks = toc + body
    idx.add(chunks, FakeEmbedder().embed_passages([c.text for c in chunks]))
    hits = hybrid.search("الارتدادات الجانبية", index=idx, embedder=FakeEmbedder())
    assert [h["guide_id"] for h in hits][:2] == ["BODY-GUIDE", "TOC-GUIDE"]


# --- guide detail page: record, versions, page image / text, search inside one guide -------------

@pytest.fixture
def guide_files(tmp_path, monkeypatch):
    """A 3-page Arabic PDF and a small registry (old -> current -> newer, plus one guide without a file)."""
    import json
    import fitz
    from app.core.config import settings
    raw, req = tmp_path / "raw", tmp_path / "requirements"
    raw.mkdir(); req.mkdir()
    doc = fitz.open()
    pages = ["المقدمة والتعريفات العامة للدليل",
             "البند 3-1 الارتدادات الجانبية لا تقل عن مترين من حدود قطعة الأرض. والارتداد الأمامي ستة أمتار.",
             "مواقف السيارات: يوفر موقف واحد على الأقل لكل وحدة سكنية، وللمحلات التجارية موقف لكل 50 م2 داخل حدود قطعة الأرض."]
    for t in pages:
        doc.new_page().insert_htmlbox(fitz.Rect(40, 40, 550, 800), f'<p dir="rtl">{t}</p>')
    doc.save(raw / "G-2.pdf")
    base = {"issuing_authority": "جهة تجريبية", "applies_to": ["residential"], "status": "collected"}
    reg = [{**base, "guide_id": "G-1", "name": "دليل تجريبي", "version": "1.0"},
           {**base, "guide_id": "G-2", "name": "دليل تجريبي", "version": "2.0", "supersedes": "G-1", "file": "G-2.pdf",
            "land_types": ["residential"], "status": "verified"},
           {**base, "guide_id": "G-3", "name": "دليل تجريبي", "version": "3.0", "supersedes": "G-2",
            "status": "unavailable"}]
    (tmp_path / "registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
    (req / "G-2.yaml").write_text(
        "guide_id: G-2\nrequirements:\n  - metric: setback_side_m\n    value: 2\n    operator: '>='\n"
        "    citation: {article: 'البند 3-1', page: 2}\n", encoding="utf-8")
    monkeypatch.setattr(settings, "guides_registry", tmp_path / "registry.json")
    monkeypatch.setattr(settings, "guides_raw_dir", raw)
    monkeypatch.setattr(settings, "requirements_dir", req)
    monkeypatch.setattr(settings, "chroma_dir", tmp_path / "index" / "chroma")
    # PyMuPDF writes generated Arabic as presentation-form glyphs that do not read back as text, so the page
    # text comes from the list above; the PDF itself still gives the page count and the rendered images
    import app.api.guide_route as gr
    from app.rag.answer import page_from_text
    monkeypatch.setattr(gr, "_page_texts", lambda guide_id, path, sig: tuple(pages))
    monkeypatch.setattr(gr, "read_pdf_page", lambda pdf, n: page_from_text(pages[n - 1]))
    return tmp_path


def test_guide_detail_gives_versions_requirements_and_page_count(guide_files):
    d = client.get("/api/guides/G-2").json()
    assert d["has_file"] and d["pages"] == 3 and d["superseded_by"] == "G-3"
    assert [v["guide_id"] for v in d["versions"]] == ["G-1", "G-2", "G-3"]
    assert [v["current"] for v in d["versions"]] == [False, True, False] and d["versions"][-1]["latest"]
    r = d["requirements"][0]
    assert r["label"] == "الارتداد الجانبي" and r["value"] == 2 and r["page"] == 2 and r["unit"] == "م"
    assert client.get("/api/guides/NO-SUCH").status_code == 404


def test_guide_without_a_file_is_described_but_has_no_pages(guide_files):
    d = client.get("/api/guides/G-3").json()
    assert d["has_file"] is False and d["status"] == "unavailable" and d["versions"][-1]["guide_id"] == "G-3"
    for path in ("/api/guides/G-3/pages/1/text", "/api/guides/G-3/pages/1/image", "/api/guides/G-3/search?q=x"):
        assert client.get(path).status_code == 404


def test_page_text_and_marks(guide_files):
    d = client.get("/api/guides/G-2/pages/2/text", params={"q": "الارتداد"}).json()
    assert d["pages"] == 3 and d["quality"] == "ok" and "مترين" in d["text"]
    assert len(d["marks"]) == 2 and all(d["text"][a:b].endswith("ارتداد") for a, b in d["marks"])
    assert client.get("/api/guides/G-2/pages/9/text").status_code == 404


def test_page_image_is_rendered_once_and_cached(guide_files):
    r = client.get("/api/guides/G-2/pages/1/image", params={"w": 200})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    cached = list((guide_files / "index" / "page_cache" / "G-2").glob("1_180_*.png"))  # nearest allowed width
    assert len(cached) == 1
    assert client.get("/api/guides/G-2/pages/1/image").content != r.content  # another width, another file


def test_search_inside_a_guide_finds_pages_with_every_word(guide_files):
    d = client.get("/api/guides/G-2/search", params={"q": "والارتدادات الجانبية"}).json()
    assert d["terms"] == ["ارتدادات", "جانبيه"] and d["total"] == 1
    hit = d["results"][0]
    assert hit["page"] == 2 and [hit["snippet"][a:b] for a, b in hit["marks"]] == ["ارتدادات", "جانبية"]
    assert client.get("/api/guides/G-2/search", params={"q": "مواقف"}).json()["results"][0]["page"] == 3
    assert client.get("/api/guides/G-2/search", params={"q": "مسبح"}).json()["total"] == 0


def test_query_terms_fold_arabic_forms():
    from app.api.guide_route import find_marks, query_terms
    assert query_terms("الارتداد الأمامي") == ["ارتداد", "امامي"]
    assert query_terms("الإرتدادات") == ["ارتدادات"]
    assert find_marks("نسبة الإرتداد الأماميّ", ["ارتداد", "امامي"]) == [(7, 13), (16, 21)]


# --- everyday questions: dialect expansion and guide titles (app/rag/query.py) -------------------

def test_expand_drops_question_words_and_adds_formal_words():
    from app.rag.query import expand
    e = expand("وين يوقف الزباين عند المحل؟")
    assert "وين" not in e.split() and "؟" not in e
    assert {"يوقف", "مواقف", "السيارات", "الزباين", "العملاء", "المحل", "المحلات", "التجارية"} <= set(e.split())
    assert expand("شروط محطة بنزين").split()[-1] == "الوقود"
    assert expand("نسبة البناء") == "نسبة البناء"  # formal text is left as it is


def test_title_matches_find_the_guide_named_after_the_activity(monkeypatch):
    import app.rag.query as query
    from app.rag.chunking import tokens
    titles = {"FACTORIES": "الاشتراطات البلدية للمصانع", "FUEL": "اشتراطات محطات الوقود",
              "GROCERY": "اشتراطات البقالات والتموينات", "RES": "اشتراطات إنشاء المباني السكنية"}
    monkeypatch.setattr(query, "_signature", lambda: "test")
    monkeypatch.setattr(query, "_titles", lambda sig: {g: set(tokens(t)) for g, t in titles.items()})
    assert [g for g, _ in query.title_matches("أبي أفتح مصنع")] == ["FACTORIES"]
    assert [g for g, _ in query.title_matches("شروط محطة بنزين")] == ["FUEL"]
    assert query.title_matches("أبي أفتح بقالة")[0][0] == "GROCERY"
    assert query.title_matches("الارتداد الجانبي") == []
    assert query.title_matches("أبي أفتح مصنع", ["RES"]) == []  # only among the guides searched


def test_search_lifts_the_guide_named_by_the_question(tmp_path, monkeypatch):
    import app.rag.query as query
    idx = GuideIndex(tmp_path / "chroma", "fake")
    named = chunk_page("صالات الإنتاج: تكون أرضيات صالات الإنتاج والتعبئة والتغليف من مواد غير قابلة للاشتعال "
                       "ومقاومة للأحماض والزيوت، مع ميول كافية نحو فتحات التصريف، وتنظف بشكل دوري حسب جدول الصيانة.",
                       guide_id="FACTORIES", version="1", page=5)
    other = [c for i in range(6) for c in chunk_page(
        f"أرضيات المحلات {i}: أرضيات من البلاط، أرضيات سهلة التنظيف.", guide_id=f"SHOP-{i}", version="1", page=1)]
    chunks = named + other
    idx.add(chunks, FakeEmbedder().embed_passages([c.text for c in chunks]))
    monkeypatch.setattr(hybrid, "_shelves", lambda: {})
    monkeypatch.setattr(query, "title_matches", lambda q, ids=None, top=3: [("FACTORIES", 1.0)])
    hits = hybrid.search("أرضيات المصنع", index=idx, embedder=FakeEmbedder(), k=3)
    assert hits[0]["guide_id"] == "FACTORIES" and hits[0]["title_match"]
    monkeypatch.setattr(hybrid, "TITLES", False)  # without the title ranking the shops' floors come first
    assert hybrid.search("أرضيات المصنع", index=idx, embedder=FakeEmbedder(), k=3)[0]["guide_id"] != "FACTORIES"


def test_reference_shelf_guides_rank_after_land_guides(tmp_path, monkeypatch):
    monkeypatch.setattr(hybrid, "TABLES", False)  # the text index alone
    import app.rag.query as query
    idx = GuideIndex(tmp_path / "chroma", "fake")
    text = "البند 2-1 مواقف السيارات للمحلات التجارية موقف لكل خمسين متر مربع من المساحة التجارية الصافية."
    chunks = chunk_page(text, guide_id="REF", version="1", page=1) + chunk_page(text, guide_id="LAND", version="1", page=1)
    idx.add(chunks, FakeEmbedder().embed_passages([c.text for c in chunks]))
    monkeypatch.setattr(query, "title_matches", lambda q, ids=None, top=3: [])
    monkeypatch.setattr(hybrid, "_shelves", lambda: {"REF": "reference", "LAND": "land"})
    assert [h["guide_id"] for h in hybrid.search("مواقف المحلات", index=idx, embedder=FakeEmbedder())] == ["LAND", "REF"]
    monkeypatch.setattr(hybrid, "_shelves", lambda: {"REF": "land", "LAND": "reference"})
    assert [h["guide_id"] for h in hybrid.search("مواقف المحلات", index=idx, embedder=FakeEmbedder())] == ["REF", "LAND"]


# --- the exact answer on a page (app/rag/answer.py) ----------------------------------------------

def _words(rows):
    """PyMuPDF-like words from rows of (block, line, y, [(x0, x1, word), ...]) on a 1000 x 1000 page."""
    return [(x0, y, x1, y + 15, w, b, ln, i) for b, ln, y, ws in rows for i, (x0, x1, w) in enumerate(ws)]


def _line(block, line, y, text, right=900, gap=8):
    out, x = [], right
    for w in text.split():
        out.append((x - 9 * len(w), x, w))
        x -= 9 * len(w) + gap
    return (block, line, y, out)


# a planning-standards page: running header, a table (label cell and figure cells far apart),
# then a paragraph the PDF stores one line per block
PARKING_PAGE = _words([
    _line(0, 0, 20, "معايير الخدمات التجارية الفصل الثامن"),
    (1, 0, 200, [(700, 900, "عدد"), (650, 695, "المحلات"), (300, 330, "15"), (200, 230, "60")]),
    (2, 0, 230, [(760, 900, "مواقف"), (700, 755, "السيارات"), (640, 695, "لكل"), (600, 635, "100م2"), (300, 330, "4"), (200, 230, "6")]),
    (3, 0, 260, [(760, 900, "مساحة"), (700, 755, "الممرات"), (300, 330, "300"), (200, 230, "5400")]),
    _line(4, 0, 320, "يقترح توفير عدد (4-6) مواقف انتظار للجمهور لكل (100) م2 من"),
    _line(5, 0, 340, "المساحة التجارية عموما، أو مكان وقوف لكل (15) م2 من محلات المواد الغذائية."),
    _line(6, 0, 380, "ويقترح توفير محلات بالمركز التجاري للحي حسب عدد السكان."),
])


def test_units_keep_table_rows_whole_and_join_prose_lines():
    from app.rag.answer import page_from_words, units
    p = page_from_words(PARKING_PAGE, 1000, 1000)
    texts = [p.text[s:e].replace("\n", " ") for s, e in units(p)]
    assert "معايير الخدمات" not in " ".join(texts)  # running header left out
    assert "مواقف السيارات لكل 100 م 2 4 6" in texts  # a table row on its own
    assert any(t.startswith("يقترح توفير") and t.endswith("الغذائية.") for t in texts)  # two line-blocks, one sentence


def test_answer_finds_the_parking_row_and_sentence_for_a_dialect_question():
    from app.rag.answer import answer, page_from_words
    p = page_from_words(PARKING_PAGE, 1000, 1000)
    a = answer(p, "وين يوقف الزباين عند المحل؟")
    texts = [x["text"].replace("\n", " ") for x in a["answer"]]
    assert any("مواقف السيارات لكل 100" in t for t in texts) and any("يقترح توفير" in t for t in texts)
    assert all("عدد المحلات 15" not in t for t in texts)
    for x in a["answer"]:  # marks are inside the answer text and land on search words
        assert x["marks"] and all(x["text"][s:e] for s, e in x["marks"])
    # boxes: fractions of the page, on the rows of the answer only (y of the table row and the paragraph)
    assert a["boxes"] and all(0 <= v <= 1 for b in a["boxes"] for v in b)
    assert {round(b[1], 2) for b in a["boxes"]} <= {0.23, 0.32, 0.34}


def test_boxes_on_one_visual_row_are_merged():
    from app.rag.answer import merge_boxes
    row = [[0.5, 0.2, 0.6, 0.22], [0.61, 0.2, 0.7, 0.22], [0.1, 0.5, 0.2, 0.52]]
    assert merge_boxes(row) == [[0.5, 0.2, 0.7, 0.22], [0.1, 0.5, 0.2, 0.52]]


def test_reversed_numbers_of_visual_order_pdfs_are_put_back():
    from app.rag.answer import page_from_words
    pres = "ﺎﻟﻤﺴﺎﺣﺔ"  # «المساحة» in presentation forms (old PDF generators)
    words = [(800, 100, 900, 115, pres, 0, 0, 0), (600, 100, 640, 115, "٠٠٠٣", 0, 0, 1)]
    assert page_from_words(words, 1000, 1000).text.endswith("3000")
    plain = [(800, 100, 900, 115, "المساحة", 0, 0, 0), (600, 100, 640, 115, "١٥٠", 0, 0, 1)]
    assert page_from_words(plain, 1000, 1000).text.endswith("150")  # logical-order PDFs are left alone


def test_page_text_with_a_query_gives_the_answer_and_its_boxes(guide_files):
    d = client.get("/api/guides/G-2/pages/3/text", params={"q": "وين يوقف الزباين؟"}).json()
    assert d["answer"] and "مواقف السيارات" in d["text"][d["answer"][0]["start"]:d["answer"][0]["end"]]
    assert d["boxes"] and len(d["boxes"][0]) == 4
    assert client.get("/api/guides/G-2/pages/3/text").json()["answer"] == []


def test_search_inside_a_guide_understands_a_dialect_question(guide_files):
    d = client.get("/api/guides/G-2/search", params={"q": "وين يوقف الزباين عند المحل؟"}).json()
    assert [h["page"] for h in d["results"]][:1] == [3]


def test_search_results_carry_the_answer_and_one_result_per_page(api_index):
    r = client.get("/api/search", params={"q": "وش نسبة البناء بالدور الأرضي", "k": 5}).json()["results"]
    assert len({(h["guide_id"], h["page"]) for h in r}) == len(r)
    top = r[0]
    assert top["answer"] and "نسبة البناء" in top["answer"][0]["text"]
    s, e = top["answer_spans"][0]
    assert top["page_text"][s:e] == top["answer"][0]["text"]


# --- library land-use tags ------------------------------------------------------

def _catalogue():
    import json
    from app.core.config import settings
    return json.loads((settings.guides_registry.parent / "catalog_manifest.json").read_text(encoding="utf-8"))["guides"]


def test_every_guide_uses_the_fixed_land_type_vocabulary():
    from app.core.schemas import LAND_TYPES
    reg = load_registry()  # the Guide model itself rejects unknown keys
    assert all(g.land_types for g in reg), "every guide has at least one tag"
    assert {t for m in _catalogue() for t in m["land_types"]} <= set(LAND_TYPES)
    assert "services" not in {t for g in reg for t in g.land_types}  # the old coarse tag is gone


def test_unknown_land_type_is_refused():
    from pydantic import ValidationError
    from app.core.schemas import Guide
    base = dict(guide_id="X", name="x", version="1", issuing_authority="y", applies_to=["residential"])
    assert Guide(**base, land_types=["residential", "fuel"]).land_types == ["residential", "fuel"]
    with pytest.raises(ValidationError):
        Guide(**base, land_types=["services"])


def test_finer_tags_leave_applies_to_as_the_analysis_expects():
    """applies_to (used by the parcel analysis) still follows from residential/commercial/mixed/general,
    as scripts/collect_catalog.py derives it: the finer library tags change nothing there."""
    reg = {g.guide_id: g for g in load_registry()}
    core = {"residential", "commercial", "mixed"}
    for m in _catalogue():
        g = reg[m["guide_id"]]
        assert m["land_types"] == g.land_types
        if g.status == GuideStatus.verified:
            continue
        want = core if "general" in m["land_types"] and m["shelf"] == "land" else core & set(m["land_types"])
        assert {p.value for p in g.applies_to} == want, g.guide_id


def test_guide_page_is_not_highlighted_without_a_search():
    """The brown sentence with a bar at the end of many DASC Najdi pages is the guide's own design (text colour
    #9A5633 in the PDF), not ours: without a query the page text has no marks and no boxes, and the page image
    endpoint takes no search at all (it renders the PDF page as is)."""
    import fitz
    from app.api import guide_route
    g = guide_route._guide("DASC-NAJDI-GUIDELINES")
    try:
        pdf = guide_route._pdf(g)
    except Exception:
        pytest.skip("guide file not downloaded")
    client = TestClient(app)
    t = client.get("/api/guides/DASC-NAJDI-GUIDELINES/pages/58/text").json()
    assert t["marks"] == [] and t["boxes"] == [] and t["answer"] == []
    doc = fitz.open(pdf)
    assert any(s["color"] == 0x9A5633 for b in doc[57].get_text("dict")["blocks"]
               for line in b.get("lines", []) for s in line["spans"] if s["text"].strip())
    r = client.get("/api/guides/DASC-NAJDI-GUIDELINES/pages/58/image", params={"w": 180, "q": "المواد"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert "q" not in guide_route.page_image.__code__.co_varnames  # the image never depends on a search


# --- reversed letters, verified tables and areas in the search ------------------------------------

def test_reversed_letters_are_learned_from_the_library_and_repaired():
    from app.rag.letters import build_fixes
    intact = "في على غير اشتراطات المباني التي يجب عندها " * 12
    swapped = "يف عىل غري اشرتاطات املباين اليت يجب عندها " * 12
    more = " ".join(f"{a}رت{b}" for a in "بسعفق" for b in "يبسك")  # the pair «رت» reversed in many words
    known = " ".join(f"{a}تر{b}" for a in "بسعفق" for b in "يبسك")
    fixes = build_fixes([("A", intact + (known + " ") * 5), ("B", swapped + (more + " ") * 3)])
    assert fixes["اشرتاطات"] == "اشتراطات"
    assert "يجب" not in fixes and "عندها" not in fixes  # a known word is never touched
    assert tokens("اشرتاطات املباين") == tokens("اشتراطات المباني")  # with the library's own list


def test_verified_table_brings_a_page_the_text_cannot(index):
    """The fuel stations guide is a scan: only its table can lead to the page."""
    q = "كم نسبة البناء المسموحة في محطة الوقود؟"
    top = hybrid.search(q, index=index, embedder=FakeEmbedder())
    fuel = [h for h in top if h["guide_id"] == "MOMAH-FUEL-STATIONS"]
    assert fuel and fuel[0]["kind"] == "table" and fuel[0]["table"][0]["clause"]
    # no numeric requirement asked: the tables stay out
    assert all(h["kind"] == "text" for h in hybrid.search("أوراق ترخيص محطة الوقود", index=index, embedder=FakeEmbedder()))


def test_codes_of_other_places_rank_lower():
    named = hybrid._area_weights("كم الارتداد في مقطع T2.2 بوادي حنيفة؟")
    assert "RCRC-WH-T2.2-2025" not in named and named["RCRC-WH-T2.1-2025"] < 1 and named["SBD-T3.1-v1.3"] < 1
    nowhere = hybrid._area_weights("كم الارتداد الأمامي للعمارة؟")
    assert nowhere["RCRC-WH-T2.2-2025"] < 1 and "MOMAH-RES-2024" not in nowhere


def test_a_page_known_from_a_table_is_labelled_not_quoted(api_index):
    r = client.get("/api/search", params={"q": "كم نسبة البناء المسموحة في محطة الوقود؟"}).json()["results"]
    hit = next(h for h in r if h["guide_id"] == "MOMAH-FUEL-STATIONS")
    assert hit["kind"] == "table" and hit["table"] and hit["answer"] == [] and hit["page_text"] == ""
