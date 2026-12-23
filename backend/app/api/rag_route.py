"""Guide text search and clause quotes (app/rag). Every text returned is the guide's own text."""
import re
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.core.config import settings
from app.ingest.versioning import load_registry
from app.rag.store import IndexNotBuilt, get_index
from app.rag.versions import searchable_guides, version_info

router = APIRouter()
SNIPPET = 420
# table-of-contents dot leaders: runs of dots, underscores or unreadable glyphs (U+FFFD) from the PDF font map
_LEADERS = re.compile(r" *[\ufffd.…·_\-\u0640]{4,} *")


def _clean(text: str) -> str:
    return _LEADERS.sub(" … ", text).strip()


@lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    return {g.guide_id: g.short_name or g.name for g in load_registry()}


def _present(hit: dict, full: bool = False, info: dict | None = None) -> dict:
    url = hit.get("url")
    text = _clean(hit["text"])
    v = (info if info is not None else version_info()).get(hit["guide_id"], {})
    return {
        "guide_id": hit["guide_id"], "guide_name": _names().get(hit["guide_id"], hit["guide_id"]),
        "version": hit.get("version"), "page": hit["page"], "printed_page": hit.get("printed_page"),
        "clause": hit.get("clause"), "text_quality": hit.get("text_quality", "ok"),
        "text" if full else "snippet": text if full or len(text) <= SNIPPET else text[:SNIPPET].rsplit(" ", 1)[0] + " …",
        "url": url, "pdf_url": f"{url}#page={hit['page']}" if url else None,
        "kind": hit.get("kind", "text"), "table": hit.get("table", []),  # records of the verified table on this page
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
    from app.rag.hybrid import search
    idx = _index()
    info = version_info()
    guides = guide or (searchable_guides(info) if versions == "current" else None)
    hits = search(q.strip(), guides, version, k=k, index=idx)  # one result per page
    files = {g.guide_id: g.file for g in load_registry()}
    return {"query": q, "versions": versions,
            "results": [{**_present(h, info=info), **_answer_on_page(h, q.strip(), files.get(h["guide_id"]))} for h in hits],
            "indexed_chunks": idx.count()}


def _answer_on_page(hit: dict, q: str, file: str | None) -> dict:
    """Where exactly the answer is: the 1-3 sentences or table rows of the hit's page that best answer the query
    (app/rag/answer.py), as the guide's own text, plus the whole page text with those spans and the search words.
    Read from the PDF page word by word; falls back to the matched passage when the file is not here."""
    from app.rag.answer import answer, find_marks, page_from_text, read_pdf_page

    page = None
    pdf = settings.guides_raw_dir / file if file else None
    if pdf and pdf.exists():
        try:
            page = read_pdf_page(pdf, int(hit["page"]))
        except Exception:  # a damaged page: keep the passage itself
            page = None
    if page is None or not page.text.strip():
        if hit.get("kind") == "table":  # no text on the page: the verified record stands, nothing is quoted
            return {"answer": [], "page_text": "", "answer_spans": [], "page_marks": []}
        page = page_from_text(hit["text"])
    a = answer(page, q)
    return {"answer": [{"text": x["text"], "marks": x["marks"]} for x in a["answer"]],
            "page_text": page.text, "answer_spans": [(x["start"], x["end"]) for x in a["answer"]],
            "page_marks": find_marks(page.text, a["terms"])}


@router.get("/sources/quote")
def source_quote(guide: str, page: int = Query(..., ge=1), q: str = ""):
    """The guide's own text for a cited page: chunks on that exact page first, search only as a fallback."""
    from app.rag.hybrid import quote
    hit = quote(guide, page, q, index=_index())
    if not hit:
        raise HTTPException(404, "لا يوجد نص مفهرس لهذا الدليل")
    return _present(hit, full=True)
