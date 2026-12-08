"""Hybrid retrieval: BM25 + bge-m3 dense (ChromaDB), reranked with bge-reranker-v2-m3."""


def search(query: str, guide_ids: list[str], k: int = 8) -> list[dict]:
    # TODO: implement BM25 + Chroma fusion (RRF) filtered by guide_ids, then rerank.
    raise NotImplementedError
