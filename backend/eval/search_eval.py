"""Search relevance on everyday questions (eval/search_queries.jsonl): hit@5 and precision@5 per question.

hit@5        at least one expected guide among the top 5 results
precision@5  share of the top 5 results that come from an expected guide
answer@5     for questions with an "answer" list: on one of the top 5 results from an expected guide, the answer
             sentence picked on its page (app/rag/answer.py, as /api/search shows it) has every key phrase

Uses the real index and embedding model, searching current versions as /api/search does.
Run from backend/:  python -m eval.search_eval  [--show]  (--show also prints the answer sentences)
"""
import argparse
import json
import sys
import time
from pathlib import Path

from app.api.rag_route import _answer_on_page
from app.rag.answer import fold_with_map
from app.rag.hybrid import search
from app.ingest.versioning import load_registry
from app.rag.store import get_index
from app.rag.versions import searchable_guides

QUERIES = Path(__file__).with_name("search_queries.jsonl")


def fold(text: str) -> str:
    """Compare as the answer finder does: alef/ya/ta-marbuta folded, spaces squeezed («100م2» = «100 م 2»)."""
    return "".join(fold_with_map(text)[0].split())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true", help="print the top 5 of every question")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE",
                    help="override a knob of app/rag/hybrid.py for this run, e.g. EXPAND=0 TITLES=0 PER_GUIDE=2")
    args = ap.parse_args(argv)
    import app.rag.hybrid as hybrid
    for kv in args.set:
        name, value = kv.split("=")
        setattr(hybrid, name, float(value) if "." in value else int(value))
    sys.stdout.reconfigure(encoding="utf-8")
    from app.rag.embedder import get_embedder
    idx, emb, guides = get_index(), get_embedder(), searchable_guides()
    search("تهيئة", guides, k=1, index=idx, embedder=emb)  # warm up (BM25 + model)
    rows = [json.loads(l) for l in QUERIES.read_text(encoding="utf-8").splitlines() if l.strip()]
    files = {g.guide_id: g.file for g in load_registry()}
    hits, prec, times = 0, 0.0, []
    asked, answered = 0, 0
    for row in rows:
        t = time.perf_counter()
        top = search(row["q"], guides, k=5, index=idx, embedder=emb)
        times.append(time.perf_counter() - t)
        ids = [h["guide_id"] for h in top]
        ok = sum(i in row["expect"] for i in ids)
        hits += ok > 0
        prec += ok / 5
        need = [fold(p) for p in row.get("answer", [])]
        texts = [" ".join(a["text"] for a in _answer_on_page(h, row["q"], files.get(h["guide_id"]))["answer"])
                 for h in top] if need or args.show else []
        good = [bool(need) and h["guide_id"] in row["expect"] and all(p in fold(t) for p in need)
                for h, t in zip(top, texts)]
        asked += bool(need)
        answered += any(good)
        mark = "" if not need else ("  answer ✓" if any(good) else "  answer ✗")
        print(f"{'✓' if ok else '✗'} {ok}/5  {row['q']}{mark}")
        if args.show:
            for h, t, g in zip(top, texts, good):
                print(f"      {'+' if h['guide_id'] in row['expect'] else ' '} {h['guide_id']} p{h['page']}"
                      f"{'  ◆' if g else ''}  {t[:160]!r}")
    n = len(rows)
    print(f"\nhit@5 {hits}/{n} = {hits / n:.2f} | precision@5 {prec / n:.2f} | "
          f"latency avg {sum(times) / n * 1000:.0f} ms, max {max(times) * 1000:.0f} ms")
    if asked:
        print(f"answer@5 {answered}/{asked} = {answered / asked:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
