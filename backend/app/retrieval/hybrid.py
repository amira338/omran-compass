"""Hybrid retrieval over the guide texts: BM25 (words) + dense embeddings, fused by Reciprocal Rank Fusion.

Also the clause quote for a cited requirement: a deterministic lookup of the chunks on that exact
guide and page first; search fills in only when the page has no usable text in the index.
No language model writes anything here: every returned text is the guide's own text.
"""
from collections import defaultdict

from rank_bm25 import BM25Okapi

from app.retrieval.chunking import tokens
from app.retrieval.store import GuideIndex, get_index

RRF_K = 60
CANDIDATES = 40  # per ranker, before fusion


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion: score(d) = sum over rankers of 1 / (k + rank), rank starting at 1."""
    score: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            score[doc] += 1.0 / (k + rank)
    return sorted(score.items(), key=lambda x: (-x[1], x[0]))


def _where(guide_ids: list[str] | None, version: str | None) -> dict | None:
    conds = []
    if guide_ids:
        conds.append({"guide_id": {"$in": list(guide_ids)}})
    if version:
        conds.append({"version": version})
    return None if not conds else conds[0] if len(conds) == 1 else {"$and": conds}


def _keep(meta: dict, guide_ids: list[str] | None, version: str | None) -> bool:
    return (not guide_ids or meta["guide_id"] in guide_ids) and (not version or meta.get("version") == version)


class _BM25Cache:
    def __init__(self):
        self.key = None
        self.bm25 = None

    def get(self, ids: list[str], docs: list[str]) -> BM25Okapi:
        key = (len(ids), ids[0] if ids else None, ids[-1] if ids else None)
        if key != self.key:
            self.bm25, self.key = BM25Okapi([tokens(d) or ["_"] for d in docs]), key
        return self.bm25


_bm25 = _BM25Cache()


def bm25_ranking(query: str, ids: list[str], docs: list[str], metas: list[dict],
                 guide_ids: list[str] | None = None, version: str | None = None, n: int = CANDIDATES) -> list[str]:
    q = tokens(query)
    if not q or not ids:
        return []
    scores = _bm25.get(ids, docs).get_scores(q)
    order = sorted((i for i in range(len(ids)) if scores[i] > 0 and _keep(metas[i], guide_ids, version)),
                   key=lambda i: (-scores[i], ids[i]))
    return [ids[i] for i in order[:n]]


def search(query: str, guide_ids: list[str] | None = None, version: str | None = None, k: int = 8,
           index: GuideIndex | None = None, embedder=None) -> list[dict]:
    """Top k chunks for a free-text query, optionally limited to some guides / one version."""
    idx = index or get_index()
    ids, docs, metas = idx.all()
    lexical = bm25_ranking(query, ids, docs, metas, guide_ids, version)
    if embedder is None:
        from app.retrieval.embedder import get_embedder
        embedder = get_embedder()
    dense = idx.dense(embedder.embed_queries([query])[0], CANDIDATES, _where(guide_ids, version))
    pos = {i: n for n, i in enumerate(ids)}
    out = []
    for doc_id, score in rrf([lexical, dense])[:k]:
        n = pos[doc_id]
        out.append({"id": doc_id, "text": docs[n], **metas[n], "score": round(score, 5),
                    "bm25_rank": lexical.index(doc_id) + 1 if doc_id in lexical else None,
                    "dense_rank": dense.index(doc_id) + 1 if doc_id in dense else None})
    return out


def quote(guide_id: str, page: int, query: str, index: GuideIndex | None = None, embedder=None,
          fallback: bool = True) -> dict | None:
    """The guide's own text behind a citation. 1) chunks on that exact guide+page, ranked by the requirement
    words (deterministic, no model); 2) only if the page has no text in the index: hybrid search in that guide."""
    idx = index or get_index()
    ids, docs, metas = idx.get({"$and": [{"guide_id": guide_id}, {"page": int(page)}]})
    if ids:
        # a page has few chunks: BM25 IDF is meaningless there, so count the query words each chunk contains
        q = set(tokens(query))
        scores = [len(q & set(tokens(d))) for d in docs]
        best = max(range(len(ids)), key=lambda i: (scores[i], -metas[i].get("n", 0)))
        return {"text": docs[best], **metas[best], "method": "page"}
    if not fallback:  # page lookup only: no embedding model is loaded
        return None
    hits = search(query, [guide_id], k=1, index=idx, embedder=embedder)
    return {**hits[0], "method": "search"} if hits else None

