"""The guide text index: ChromaDB on disk (data/index/chroma, not in git) with our own embeddings.

Chroma is given vectors we computed (embedder.py), never its own embedding function, so reading the
index (quotes by page, BM25) does not load any model.
"""
import re
from functools import lru_cache
from pathlib import Path

from app.core.config import settings
from app.retrieval.chunking import Chunk


class IndexNotBuilt(RuntimeError):
    pass


def collection_name(model: str) -> str:
    return "guides__" + re.sub(r"[^A-Za-z0-9]+", "-", model).strip("-").lower()[:50]


class GuideIndex:
    def __init__(self, path: Path, model: str):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(path), settings=ChromaSettings(anonymized_telemetry=False))
        self.col = self.client.get_or_create_collection(collection_name(model), embedding_function=None,
                                                        metadata={"hnsw:space": "cosine", "embedding_model": model})
        self._all = None

    # --- writing -------------------------------------------------------------------------
    def add(self, chunks: list[Chunk], embeddings) -> None:
        if not chunks:
            return
        self.col.upsert(ids=[c.id for c in chunks], documents=[c.text for c in chunks],
                        metadatas=[c.metadata() for c in chunks], embeddings=[list(map(float, e)) for e in embeddings])
        self._all = None

    def set_version_fields(self, info: dict[str, dict]) -> int:
        """Write status / superseded / in_use (app/retrieval/versions.py) into every chunk's metadata.
        Metadata only: the embeddings are not recomputed. Returns the number of chunks changed."""
        ids, _, metas = self.all()
        fields = ("status", "superseded", "in_use")
        upd_ids, upd_metas = [], []
        for i, m in zip(ids, metas):
            v = info.get(m["guide_id"])
            if v and any(m.get(f) != v[f] for f in fields):
                upd_ids.append(i)
                upd_metas.append({**m, **{f: v[f] for f in fields}})
        for n in range(0, len(upd_ids), 500):
            self.col.update(ids=upd_ids[n:n + 500], metadatas=upd_metas[n:n + 500])
        self._all = None
        return len(upd_ids)

    def delete_guide(self, guide_id: str) -> None:
        self.col.delete(where={"guide_id": guide_id})
        self._all = None

    # --- reading -------------------------------------------------------------------------
    def count(self) -> int:
        return self.col.count()

    def guides(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for m in self.all()[2]:
            out[m["guide_id"]] = out.get(m["guide_id"], 0) + 1
        return out

    def all(self) -> tuple[list[str], list[str], list[dict]]:
        """Every chunk (ids, texts, metadata); cached for BM25."""
        if self._all is None:
            got = self.col.get(include=["documents", "metadatas"])
            self._all = (got["ids"], got["documents"], got["metadatas"])
        return self._all

    def get(self, where: dict) -> tuple[list[str], list[str], list[dict]]:
        got = self.col.get(where=where, include=["documents", "metadatas"])
        return got["ids"], got["documents"], got["metadatas"]

    def dense(self, query_embedding, k: int, where: dict | None) -> list[str]:
        n = min(k, self.count())
        if n == 0:
            return []
        res = self.col.query(query_embeddings=[list(map(float, query_embedding))], n_results=n, where=where,
                             include=[])
        return res["ids"][0]


@lru_cache(maxsize=1)
def get_index() -> GuideIndex:
    idx = GuideIndex(settings.chroma_dir, settings.embedding_model)
    if idx.count() == 0:
        raise IndexNotBuilt("فهرس نصوص الأدلة غير مبني بعد. شغّل: python scripts/build_index.py")
    return idx
