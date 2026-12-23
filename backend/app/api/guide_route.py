"""One guide in detail: its record and versions, its pages as images and as text, and search inside it.

Everything here reads the official PDF itself (PyMuPDF), not the search index, so a guide can be read
and searched as soon as its file is downloaded. Rendered page images are cached under
data/index/page_cache (gitignored). Nothing about the user is stored.
"""
import json
import math
import re
from functools import lru_cache
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.core.config import settings
from app.core.schemas import Guide
from app.ingest.normalize import normalize
from app.ingest.versioning import load_registry
from app.rag.answer import answer, find_marks, fold_with_map, query_terms, read_pdf_page
from app.rag.chunking import page_status, printed_page

router = APIRouter()

IMAGE_WIDTHS = (180, 1000, 1600)  # thumbnail, viewer, zoom
SNIPPET_SIDE = 90  # characters kept on each side of the first match
MAX_PAGE_HITS = 60


def cache_dir() -> Path:
    return settings.chroma_dir.parent / "page_cache"


# --- the record ------------------------------------------------------------------------------

def _registry() -> dict[str, Guide]:
    return {g.guide_id: g for g in load_registry()}


def _guide(guide_id: str) -> Guide:
    g = _registry().get(guide_id)
    if not g:
        raise HTTPException(404, "الدليل غير موجود في السجل")
    return g


def _pdf(g: Guide) -> Path:
    path = settings.guides_raw_dir / g.file if g.file else None
    if not path or not path.exists():
        raise HTTPException(404, "ملف هذا الدليل غير متاح بعد؛ يمكن فتحه من مصدره الرسمي")
    return path


def _brief(g: Guide) -> dict:
    return {"guide_id": g.guide_id, "name": g.short_name or g.name, "version": g.version,
            "published": g.published, "effective_date": g.effective_date, "status": g.status.value,
            "has_file": bool(g.file and (settings.guides_raw_dir / g.file).exists())}


def lineage(guide_id: str, reg: dict[str, Guide]) -> list[dict]:
    """The guide's versions, oldest first: follow `supersedes` back and the guides that supersede it forward."""
    back, cur, seen = [], reg.get(guide_id), {guide_id}
    while cur and cur.supersedes and cur.supersedes not in seen and cur.supersedes in reg:
        seen.add(cur.supersedes)
        cur = reg[cur.supersedes]
        back.append(cur)
    forward, cur = [], guide_id
    while True:
        nxt = next((g for g in reg.values() if g.supersedes == cur and g.guide_id not in seen), None)
        if not nxt:
            break
        seen.add(nxt.guide_id)
        forward.append(nxt)
        cur = nxt.guide_id
    chain = list(reversed(back)) + [reg[guide_id]] + forward
    return [{**_brief(g), "current": g.guide_id == guide_id, "latest": i == len(chain) - 1}
            for i, g in enumerate(chain)]


@lru_cache(maxsize=1)
def _metric_labels() -> dict[str, dict]:
    rules = yaml.safe_load(settings.rules_file.read_text(encoding="utf-8")) or {}
    return rules.get("metrics", {})


def requirements(guide_id: str) -> list[dict]:
    """The verified numeric requirements of the guide (data/guides/requirements/<id>.yaml), if any."""
    path = settings.requirements_dir / f"{guide_id}.yaml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    labels = _metric_labels()
    out = []
    for r in data.get("requirements", []):
        m = labels.get(r.get("metric"), {})
        cit = r.get("citation") or {}
        out.append({"metric": r.get("metric"), "label": m.get("label", r.get("metric")), "unit": m.get("unit", ""),
                    "value": r.get("value"), "operator": r.get("operator"), "when": r.get("when"),
                    "note": r.get("note"), "applies_to": r.get("applies_to", []),
                    "article": cit.get("article"), "page": cit.get("page"), "printed_page": cit.get("printed_page")})
    return out


def other_requirements(guide_id: str) -> list[dict]:
    """What the guide also requires, in words: rules the project form has no field to compare with."""
    path = settings.requirements_dir / f"{guide_id}.yaml"
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [{"text": r["text"], **{k: r["citation"].get(k) for k in ("article", "page", "printed_page")}}
            for r in data.get("other", []) + ([data["refers"]] if data.get("refers") else [])]


def _index_stats(guide_id: str) -> dict | None:
    path = settings.chroma_dir.parent / "build_manifest.json"
    if not path.exists():
        return None
    m = json.loads(path.read_text(encoding="utf-8")).get(guide_id)
    if not m:
        return None
    return {"chunks": m.get("chunks"), "empty_pages": m.get("empty_pages", []), "garbled_pages": m.get("garbled_pages", [])}


@router.get("/guides/{guide_id}")
def guide_detail(guide_id: str):
    reg = _registry()
    g = reg.get(guide_id)
    if not g:
        raise HTTPException(404, "الدليل غير موجود في السجل")
    has_file = _brief(g)["has_file"]
    pages = g.pages
    if has_file:
        pages = _page_count(*_signature(_pdf(g)))
    return {
        **g.model_dump(mode="json"), "pages": pages, "has_file": has_file,
        "versions": lineage(guide_id, reg),
        "related": [_brief(reg[r]) for r in g.related_versions if r in reg],
        "superseded_by": next((x.guide_id for x in reg.values() if x.supersedes == guide_id), None),
        "requirements": requirements(guide_id),
        "other_requirements": other_requirements(guide_id),
        "index": _index_stats(guide_id),
    }


# --- pages -----------------------------------------------------------------------------------

def _signature(path: Path) -> tuple[str, str]:
    st = path.stat()
    return str(path), f"{st.st_size}:{int(st.st_mtime)}"


@lru_cache(maxsize=8)
def _page_texts(guide_id: str, path: str, signature: str) -> tuple[str, ...]:
    """Raw text of every page (PyMuPDF). Cached per file version; a few guides at a time."""
    import fitz

    with fitz.open(path) as doc:
        return tuple(p.get_text("text") for p in doc)


@lru_cache(maxsize=256)
def _page_count(path: str, signature: str) -> int:
    import fitz

    with fitz.open(path) as doc:
        return doc.page_count


def _pages_of(g: Guide) -> tuple[str, ...]:
    return _page_texts(g.guide_id, *_signature(_pdf(g)))


def _check_page(n: int, pages: tuple[str, ...] | int) -> None:
    total = pages if isinstance(pages, int) else len(pages)
    if not 1 <= n <= total:
        raise HTTPException(404, f"رقم الصفحة خارج الدليل (1 إلى {total})")


@router.get("/guides/{guide_id}/pages/{n}/image")
def page_image(guide_id: str, n: int, w: int = Query(1000)):
    """The original page as a PNG, `w` pixels wide (180, 1000 or 1600). Rendered once, then served from cache."""
    import fitz

    g = _guide(guide_id)
    pdf = _pdf(g)
    width = min(IMAGE_WIDTHS, key=lambda x: abs(x - w))
    _, sig = _signature(pdf)
    out = cache_dir() / guide_id / f"{n}_{width}_{sig.replace(':', '-')}.png"
    if not out.exists():
        with fitz.open(pdf) as doc:
            _check_page(n, doc.page_count)
            page = doc[n - 1]
            zoom = width / page.rect.width
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix(".part")
            pix.save(str(tmp), output="png")
            tmp.replace(out)
    return FileResponse(out, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


# --- matching: shared with the answer finder (app/rag/answer.py) ---------------------------------------




def _shown(raw: str) -> str:
    """Page text as shown: normalized (ligatures and digits fixed), lines kept, blank runs collapsed."""
    t = normalize(raw)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


@router.get("/guides/{guide_id}/pages/{n}/text")
def page_text(guide_id: str, n: int, q: str = ""):
    """The page's own text, read word by word and cleaned for reading. `quality`: ok / empty (scanned image) /
    garbled (broken font). With `q`: `marks` (the search words in `text`), `answer` (the 1-3 sentences or table
    rows that best answer it, as [start, end) spans of `text`) and `boxes` (where those are on the page image,
    as fractions [x0, y0, x1, y1] of the page width and height)."""
    g = _guide(guide_id)
    pdf = _pdf(g)
    total = _page_count(*_signature(pdf))
    _check_page(n, total)
    page = read_pdf_page(pdf, n)
    text = page.text if page.quality != "empty" else ""
    out = {"guide_id": guide_id, "page": n, "pages": total, "printed_page": page.printed, "quality": page.quality,
           "text": text, "marks": [], "answer": [], "boxes": []}
    if q.strip() and text:
        a = answer(page, q)
        out.update(marks=find_marks(text, a["terms"]), answer=[{"start": x["start"], "end": x["end"]} for x in a["answer"]],
                   boxes=a["boxes"])
    return out


def concepts(q: str) -> list[list[str]]:
    """One group per subject word of the query: the word, plus the formal words of a dialect word
    (app/rag/query.py). A page matches a group when it has any of its words."""
    from app.rag.query import FILLER, SYNONYMS
    from app.rag.chunking import tokens

    out = []
    for raw in re.findall(r"\S+", q):
        toks = tokens(raw)
        if not toks or all(t in FILLER for t in toks):
            continue
        group = query_terms(raw)
        for t in toks:
            if t in SYNONYMS:
                group += [x for x in query_terms(SYNONYMS[t]) if x not in group]
        if group:
            out.append(group)
    return out


@router.get("/guides/{guide_id}/search")
def search_in_guide(guide_id: str, q: str = Query(..., min_length=1)):
    """Pages of this guide that contain the search words, best first, each with a short snippet and the spans
    to highlight in it. One or two words: every word must be on the page; a longer (or dialect) question:
    most of its subject words, each found as written or in its formal form. Reads the PDF text directly:
    works before the guide is indexed."""
    g = _guide(guide_id)
    pages = _pages_of(g)
    groups = concepts(q)
    if not groups:
        raise HTTPException(422, "اكتب كلمة للبحث")
    dialect = any(len(grp) > 1 for grp in groups)  # a word that had to be put in formal terms
    need = (math.ceil(0.5 * len(groups)) if dialect
            else len(groups) if len(groups) <= 2 else math.ceil(0.6 * len(groups)))
    terms = [t for grp in groups for t in grp]
    hits = []
    for n, raw in enumerate(pages, start=1):
        if page_status(raw) == "empty":
            continue
        text = _shown(raw)
        folded, _ = fold_with_map(text)
        found = sum(1 for grp in groups if any(t in folded for t in grp))
        if found < need:
            continue
        marks = find_marks(text, terms)
        a = max(0, marks[0][0] - SNIPPET_SIDE)
        b = min(len(text), marks[0][1] + SNIPPET_SIDE)
        a = text.rfind(" ", 0, a) + 1 if a else 0  # start and end on word breaks
        e = text.find(" ", b)
        b = len(text) if e == -1 else e
        snippet = text[a:b].replace("\n", " ")
        hits.append({"page": n, "printed_page": printed_page(raw, n), "count": len(marks), "found": found,
                     "quality": page_status(raw), "snippet": snippet,
                     "marks": [(s - a, e2 - a) for s, e2 in marks if s >= a and e2 <= b],
                     "prefix": a > 0, "suffix": b < len(text)})
    hits.sort(key=lambda h: (-h["found"], h["quality"] != "ok", -h["count"], h["page"]))
    return {"query": q, "terms": terms, "pages": len(pages), "total": len(hits), "results": hits[:MAX_PAGE_HITS]}
