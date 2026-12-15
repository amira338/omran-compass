"""Evaluation.

golden_set.jsonl: 10 questions whose answers come from the verified requirement tables
(data/guides/requirements/*.yaml): each names the guide and the PDF page that holds the answer.
conflict_cases.jsonl: the known conflicts between the Wadi Hanifa code and the ministry guide
(checked by backend/tests/test_conflict_cases.py and test_compliance.py).

Retrieval (needs the index: python -m scripts.build_index, from backend/):
    hit@5         the right guide AND page among the top 5 chunks, searching every indexed guide
    hit@5 current the same, searching the default set of /api/search: superseded versions left out,
                  except those the rule engine still uses (app/retrieval/versions.py)
    hit@5 guide   the same, with the search limited to the expected guide
    MRR@5         mean reciprocal rank of the first right chunk (0 when absent)

Run from backend/:  python ../eval/run_eval.py [--k 5]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))


def load(name):
    return [json.loads(line) for line in (HERE / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def citation_match(pred: dict, exp: dict) -> bool:
    return all(pred.get(k) == exp.get(k) for k in ("guide_id", "article", "page"))


def first_hit(hits: list[dict], exp: dict) -> int | None:
    for rank, h in enumerate(hits, start=1):
        if h["guide_id"] == exp["guide_id"] and h["page"] == exp["page"]:
            return rank
    return None


def retrieval(golden: list[dict], k: int) -> dict:
    from app.retrieval.hybrid import search
    from app.retrieval.store import get_index
    from app.retrieval.versions import searchable_guides

    idx = get_index()
    current = searchable_guides()
    rows, hit, hit_c, hit_g, rr, rr_c = [], 0, 0, 0, 0.0, 0.0
    for q in golden:
        exp = q["expected"]
        r_all = first_hit(search(q["question"], k=k, index=idx), exp)
        r_cur = first_hit(search(q["question"], current, k=k, index=idx), exp)
        r_g = first_hit(search(q["question"], [exp["guide_id"]], k=k, index=idx), exp)
        hit += r_all is not None
        hit_c += r_cur is not None
        hit_g += r_g is not None
        rr += 1 / r_all if r_all else 0
        rr_c += 1 / r_cur if r_cur else 0
        rows.append((q["id"], exp["guide_id"], exp["page"], r_all, r_cur, r_g))
    n = len(golden)
    return {"n": n, "k": k, "hit_at_k": hit / n, "hit_at_k_current": hit_c / n, "hit_at_k_guide_filter": hit_g / n,
            "mrr": rr / n, "mrr_current": rr_c / n, "current_guides": len(current),
            "rows": rows, "indexed_chunks": idx.count(), "indexed_guides": idx.guides()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    args = ap.parse_args()
    golden, conflicts = load("golden_set.jsonl"), load("conflict_cases.jsonl")
    print(f"golden questions: {len(golden)} | conflict cases: {len(conflicts)}")
    r = retrieval(golden, args.k)
    print(f"index: {r['indexed_chunks']} chunks in {len(r['indexed_guides'])} guides")
    for qid, gid, page, ra, rc, rg in r["rows"]:
        print(f"  {qid} {gid} p{page}: rank {ra or '-'} (all versions) | {rc or '-'} (current) | {rg or '-'} (this guide)")
    print(f"hit@{r['k']}: all versions {r['hit_at_k']:.0%} | current versions ({r['current_guides']} guides, "
          f"the /api/search default) {r['hit_at_k_current']:.0%} | guide filter {r['hit_at_k_guide_filter']:.0%}")
    print(f"MRR@{r['k']}: all versions {r['mrr']:.2f} | current versions {r['mrr_current']:.2f}")
