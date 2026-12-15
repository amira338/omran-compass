"""Guide text search and clause quotes (app/retrieval). Every text returned is the guide's own text."""
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.ingest.versioning import load_registry
from app.retrieval.store import IndexNotBuilt, get_index
from app.retrieval.versions import searchable_guides, version_info

router = APIRouter()
SNIPPET = 420


@lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    return {g.guide_id: g.short_name or g.name for g in load_registry()}


def _present(hit: dict, full: bool = False, info: dict | None = None) -> dict:
    url = hit.get("url")
    text = hit["text"]
    v = (info if info is not None else version_info()).get(hit["guide_id"], {})
    return {
        "guide_id": hit["guide_id"], "guide_name": _names().get(hit["guide_id"], hit["guide_id"]),
        "version": hit.get("version"), "page": hit["page"], "printed_page": hit.get("printed_page"),
        "clause": hit.get("clause"), "text_quality": hit.get("text_quality", "ok"),
        "text" if full else "snippet": text if full or len(text) <= SNIPPET else text[:SNIPPET].rsplit(" ", 1)[0] + " …",
        "url": url, "pdf_url": f"{url}#page={hit['page']}" if url else None,
        "status": v.get("status"), "superseded": bool(v.get("superseded")), "in_use": bool(v.get("in_use")),
        **({"score": hit["score"]} if "score" in hit else {}),
        **({"method": hit["method"]} if "method" in hit else {}),
    }


def _index():
    try:
        return get_index()
    except IndexNotBuilt as e:
        raise HTTPException(503, str(e))


@router.get("/search")
def search_guides(q: str = Query(..., description="نص البحث"), guide: list[str] | None = Query(None),
                  version: str | None = None, k: int = Query(8, ge=1, le=30),
                  versions: Literal["current", "all"] = "current"):
    """Free-text search across the indexed guides: BM25 + dense embeddings, fused by RRF.
    versions=current (default) leaves out superseded versions, except those the rule engine still uses;
    versions=all searches every indexed version. A guide named in `guide` is always searched."""
    if not q.strip():
        raise HTTPException(422, "اكتب نصاً للبحث")
    from app.retrieval.hybrid import search
    idx = _index()
    info = version_info()
    guides = guide or (searchable_guides(info) if versions == "current" else None)
    hits = search(q.strip(), guides, version, k=k, index=idx)
    return {"query": q, "versions": versions, "results": [_present(h, info=info) for h in hits],
            "indexed_chunks": idx.count()}


@router.get("/sources/quote")
def source_quote(guide: str, page: int = Query(..., ge=1), q: str = ""):
    """The guide's own text for a cited page: chunks on that exact page first, search only as a fallback."""
    from app.retrieval.hybrid import quote
    hit = quote(guide, page, q, index=_index())
    if not hit:
        raise HTTPException(404, "لا يوجد نص مفهرس لهذا الدليل")
    return _present(hit, full=True)
