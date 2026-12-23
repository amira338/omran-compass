"""The verified requirement tables (data/guides/requirements) as something the search can find.

Each record was read on the page image, so it is reliable where the page's own text is not: scanned pages have
no text at all and some files garble it. A record is searched by its guide's title, topic, note, clause and
activity, and leads to the guide page it was read from. It only takes part when the question asks about a
numeric requirement of the same topic (topics_of).
"""
import hashlib
from functools import lru_cache

import numpy as np
import yaml
from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.rag.chunking import tokens


def _signature() -> str:
    files = sorted(settings.requirements_dir.glob("*.yaml"))
    st = settings.guides_registry.stat()
    return f"{len(files)}:{max((f.stat().st_mtime_ns for f in files), default=0)}:{st.st_mtime_ns}"


@lru_cache(maxsize=2)
def _load(signature: str) -> tuple[list[dict], BM25Okapi | None]:
    from app.ingest.activities import labels, named_in
    from app.ingest.versioning import load_registry
    from app.rag.ask import OPS, TOPICS, UNITS, _fmt

    names, out = labels(), []
    guides = {g.guide_id: g for g in load_registry()}
    for path in sorted(settings.requirements_dir.glob("*.yaml")):
        g = guides.get(path.stem)
        if g is None:
            continue
        for rec in yaml.safe_load(path.read_text(encoding="utf-8")).get("requirements") or []:
            if rec["metric"] not in TOPICS:
                continue
            c = rec["citation"]
            activities = " ".join(names[k] for k in sorted(named_in(rec.get("when"))))
            about = f"{TOPICS[rec['metric']][0]} {rec.get('note') or ''} {c['article']} {activities}".strip()
            value = "" if rec.get("value") is None else \
                f"{OPS.get(rec.get('operator', ''), '')} {_fmt(rec['value'])}{UNITS.get(rec['metric'], '')}".strip()
            out.append({"value": value, "guide_id": g.guide_id, "version": g.version, "page": c["page"], "clause": c["article"],
                        "printed_page": c.get("printed_page"), "url": g.source_url, "metric": rec["metric"],
                        "text": f"{TOPICS[rec['metric']][0]}: {rec.get('note') or c['article']}",
                        "passage": f"{g.short_name or g.name}: {about}",
                        "words": tokens(about) + sorted(set(tokens(f"{g.name} {g.short_name or ''}")))})
    return out, BM25Okapi([r["words"] for r in out]) if out else None


def records() -> list[dict]:
    return _load(_signature())[0]


# --- vectors, computed once per record text and kept beside the index --------------------------------

def _file():
    return settings.chroma_dir.parent / "table_vectors.npz"


def _key(passage: str) -> str:
    return hashlib.sha1(f"{settings.embedding_model}|{passage}".encode()).hexdigest()


@lru_cache(maxsize=2)
def _stored(stamp: int) -> dict[str, np.ndarray]:
    with np.load(_file()) as z:
        return dict(zip(z["keys"].tolist(), z["vectors"]))


def _vectors() -> dict[str, np.ndarray]:
    return _stored(_file().stat().st_mtime_ns) if _file().exists() else {}


def embed_records(embedder) -> int:
    """Compute the vectors of new or changed records (scripts/build_index.py). Returns how many were computed."""
    have, recs = _vectors(), records()
    missing = sorted({r["passage"] for r in recs if _key(r["passage"]) not in have})
    if missing:
        have = {**have, **{_key(p): v for p, v in zip(missing, embedder.embed_passages(missing))}}
    keep = sorted({_key(r["passage"]) for r in recs})
    if keep:
        np.savez(_file(), keys=np.array(keep), vectors=np.array([have[k] for k in keep], dtype=np.float32))
    return len(missing)


def table_rankings(question: str, query_words: list[str], query_vector, guide_ids: list[str] | None,
                   n: int) -> list[list[dict]]:
    """Two rankings of the records on the question's topic, by words and by meaning; empty when the question
    asks for no numeric requirement. A record with no stored vector is still found by its words."""
    from app.rag.ask import topics_of
    metrics = set(topics_of(question))
    recs, bm25 = _load(_signature())
    if not metrics or bm25 is None:
        return []
    allowed = set(guide_ids) if guide_ids else None
    ok = [i for i, r in enumerate(recs) if r["metric"] in metrics and (allowed is None or r["guide_id"] in allowed)]
    scores = bm25.get_scores(query_words)
    by_words = sorted((i for i in ok if scores[i] > 0), key=lambda i: (-scores[i], i))[:n]
    vectors = _vectors()
    near = {i: float(np.dot(v, query_vector)) for i in ok
            if (v := vectors.get(_key(recs[i]["passage"]))) is not None and len(v) == len(query_vector)}
    by_meaning = sorted(near, key=lambda i: (-near[i], i))[:n]
    return [[recs[i] for i in order] for order in (by_words, by_meaning) if order]
