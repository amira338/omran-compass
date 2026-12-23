"""Hybrid retrieval over the guide texts: BM25 (words) + dense embeddings, fused by Reciprocal Rank Fusion.

Also the clause quote for a cited requirement: a deterministic lookup of the chunks on that exact
guide and page first; search fills in only when the page has no usable text in the index.
No language model writes anything here: every returned text is the guide's own text.
"""
import re
from collections import defaultdict

from rank_bm25 import BM25Okapi

from app.rag.chunking import is_toc, tokens
from app.rag.store import GuideIndex, get_index

RRF_K = 60
CANDIDATES = 40  # per ranker, before fusion
TOC_WEIGHT = 0.5  # table-of-contents chunks keep half their fused score: found, but after the text itself
GARBLED_WEIGHT = 1.0  # garbled pages keep their score: measured on eval/search_queries.jsonl, demoting them
# cost precision (the main residential and parking guides have many partly readable "garbled" pages)
REFERENCE_WEIGHT = 0.8  # guides on the reference shelf (health rules, fees, road works) unless named by the query
EXPAND = True  # dialect / question words -> formal search words (app/rag/query.py)
TITLES = True  # a third ranking: the best chunks of the guides whose title carries the search words
TITLE_LIFT = 1.0  # the guide whose title fits the question best gets its score doubled, the others in proportion
OTHER_AREA_WEIGHT = 0.5  # codes of another area or transect than the one the question names
NO_AREA_WEIGHT = 0.8  # special-area codes when the question names no place
TABLES = True  # verified requirement tables take part in questions about a numeric requirement
TABLE_SHOWN = 3  # records of a table shown with one result
PER_GUIDE = 0  # at most this many pages of one guide in the results; 0 = no cap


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

    def get(self, ids: list[str], docs: list[str], metas: list[dict]) -> BM25Okapi:
        key = (len(ids), ids[0] if ids else None, ids[-1] if ids else None)
        if key != self.key:
            from app.rag.query import title_words
            titles = title_words()
            self.bm25 = BM25Okapi([tokens(d) + sorted(titles.get(m["guide_id"], ())) or ["_"]
                                   for d, m in zip(docs, metas)])
            self.key = key
        return self.bm25


_bm25 = _BM25Cache()


def bm25_ranking(query: str, ids: list[str], docs: list[str], metas: list[dict],
                 guide_ids: list[str] | None = None, version: str | None = None, n: int = CANDIDATES) -> list[str]:
    q = tokens(query)
    if not q or not ids:
        return []
    scores = _bm25.get(ids, docs, metas).get_scores(q)
    order = sorted((i for i in range(len(ids)) if scores[i] > 0 and _keep(metas[i], guide_ids, version)),
                   key=lambda i: (-scores[i], ids[i]))
    return [ids[i] for i in order[:n]]


def _shelves() -> dict[str, str]:
    from app.ingest.versioning import load_registry
    return {g.guide_id: g.shelf for g in load_registry()}


def _title_share(query_words: list[str], guide_ids: set[str]) -> dict[str, float]:
    """How well each guide's title fits the question: BM25 over the titles, as a share of the best one."""
    from app.rag.query import title_words
    titles = title_words()
    names = sorted(titles)
    if not names:
        return {}
    scores = BM25Okapi([sorted(titles[g]) or ["_"] for g in names]).get_scores(query_words)
    best = max(scores)
    return {g: s / best for g, s in zip(names, scores) if s > 0 and g in guide_ids} if best > 0 else {}


_CODE = re.compile(r"T\s?(\d(?:\.\d)?)", re.I)
# words of the area names that do not tell one area from another
_AREA_COMMON = {"منطقه", "منطقة", "الرياض", "رياض", "مدينه", "مخططات", "برنامج", "محاور", "عام", "طرق", "رئيسيه", "طراز"}


def _area_weights(query: str) -> dict[str, float]:
    """Special-area codes against what the question says about the place. A question that names a transect (T2.2)
    is not about the codes of the other transects; one that names an area is not about the other areas; one that
    names no place is first about the general guides. The others stay in the results, lower down."""
    from app.ingest.versioning import load_registry
    asked = set(_CODE.findall(query))
    words = " ".join(tokens(query))
    special = [g for g in load_registry() if g.scope.value == "special"]
    areas = {g.guide_id: [w for w in tokens(g.area or "") if len(w) >= 4 and w not in _AREA_COMMON] for g in special}
    in_area = {gid for gid, ws in areas.items() if ws and all(w in words for w in ws)}
    out = {}
    for g in special:
        codes = set(_CODE.findall(g.guide_id))
        if (asked and codes and not asked & codes) or (in_area and g.guide_id not in in_area):
            out[g.guide_id] = OTHER_AREA_WEIGHT
        elif not asked and not in_area:
            out[g.guide_id] = NO_AREA_WEIGHT
    return out


def search(query: str, guide_ids: list[str] | None = None, version: str | None = None, k: int = 8,
           index: GuideIndex | None = None, embedder=None) -> list[dict]:
    """Top k pages for a free-text query, optionally limited to some guides / one version: one hit per page,
    carrying the best passage of that page.

    Rankings fused by RRF, page by page: BM25 on the expanded query, where every passage also carries the words
    of its guide's title; dense similarity; the best passages of the guides whose title names the activity; and,
    for a question about a numeric requirement, the verified tables (app/rag/tables.py), which reach pages with
    no readable text. Guides whose title fits the question are lifted; table-of-contents passages, garbled pages
    and reference-shelf guides keep only part of their score.
    A page known only from a table has kind="table"; `table` lists the records that led to a page."""
    from app.rag.query import expand, title_matches
    from app.rag.tables import table_rankings

    idx = index or get_index()
    ids, docs, metas = idx.all()
    q = expand(query) if EXPAND else query
    lexical = bm25_ranking(q, ids, docs, metas, guide_ids, version)
    if embedder is None:
        from app.rag.embedder import get_embedder
        embedder = get_embedder()
    qv = embedder.embed_queries([q])[0]
    dense = idx.dense(qv, CANDIDATES, _where(guide_ids, version))
    rankings = [lexical, dense]
    named = [g for g, _ in title_matches(query, guide_ids)] if TITLES and not version else []
    if named:
        # best chunks inside the named guides: dense first, then lexical, interleaved
        d_in = idx.dense(qv, 10, _where(named, None))
        l_in = bm25_ranking(q, ids, docs, metas, named, None, n=10)
        titled = []
        for pair in zip(d_in + [None] * 10, l_in + [None] * 10):
            titled += [x for x in pair if x and x not in titled]
        rankings.append(titled[:12])

    pos = {i: n for n, i in enumerate(ids)}
    score: dict[tuple[str, int], float] = defaultdict(float)
    passage: dict[tuple[str, int], tuple[float, str]] = {}  # page -> its best passage so far
    for ranking in rankings:
        rank, seen = 0, set()
        for doc_id in ranking:
            n = pos[doc_id]
            page = (metas[n]["guide_id"], metas[n]["page"])
            if page in seen:
                continue
            seen.add(page)
            rank += 1
            s = 1.0 / (RRF_K + rank)
            s *= TOC_WEIGHT if is_toc(docs[n]) else 1.0
            s *= GARBLED_WEIGHT if metas[n].get("text_quality") == "garbled" else 1.0
            score[page] += s
            if page not in passage or s > passage[page][0]:
                passage[page] = (s, doc_id)
    from_table: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for ranking in table_rankings(query, tokens(q), qv, guide_ids, CANDIDATES) if TABLES and not version else []:
        rank, seen = 0, set()
        for rec in ranking:
            page = (rec["guide_id"], rec["page"])
            if rec not in from_table[page]:
                from_table[page].append(rec)
            if page not in seen:
                seen.add(page)
                rank += 1
                score[page] += 1.0 / (RRF_K + rank)

    shelf = _shelves()
    fit = _title_share(tokens(q), {g for g, _ in score}) if TITLES else {}
    area = _area_weights(query) if not guide_ids or len(guide_ids) > 1 else {}
    for page in score:
        score[page] *= area.get(page[0], 1.0)
        score[page] *= 1 + TITLE_LIFT * fit.get(page[0], 0.0)
        if shelf.get(page[0]) == "reference" and page[0] not in named:
            score[page] *= REFERENCE_WEIGHT

    out, per = [], {}
    for page, s in sorted(score.items(), key=lambda x: (-x[1], x[0])):
        if len(out) == k:
            break
        gid = page[0]
        if PER_GUIDE and per.get(gid, 0) >= PER_GUIDE:
            continue
        per[gid] = per.get(gid, 0) + 1
        recs = from_table.get(page, [])
        table = {"table": [{"text": r["text"], "value": r["value"], "clause": r["clause"]} for r in recs[:TABLE_SHOWN]]} if recs else {}
        if page in passage:
            doc_id = passage[page][1]
            n = pos[doc_id]
            hit = {"id": doc_id, "text": docs[n], **metas[n], "kind": "text"}
        else:  # known from the table only: no passage of this page ranked, or the page has no text at all
            r = recs[0]
            doc_id = f"table:{gid}:{page[1]}"
            hit = {"id": doc_id, "kind": "table", "text_quality": "ok",
                   **{f: r[f] for f in ("text", "guide_id", "version", "page", "printed_page", "clause", "url")}}
        out.append({**hit, **table, "score": round(s, 5),
                    "bm25_rank": lexical.index(doc_id) + 1 if doc_id in lexical else None,
                    "dense_rank": dense.index(doc_id) + 1 if doc_id in dense else None,
                    "title_match": gid in named})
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

