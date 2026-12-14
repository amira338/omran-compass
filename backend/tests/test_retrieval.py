"""Chunking metadata, RRF, BM25 words, the page-first quote lookup and the search endpoints.
No model is downloaded: a small deterministic fake embedder stands in for the ONNX model."""
import hashlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.retrieval import hybrid, store
from app.retrieval.chunking import chunk_page, clause_of, page_status, printed_page, tokens
from app.retrieval.store import GuideIndex, IndexNotBuilt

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
