"""Page retrieval on questions the search was NOT tuned on (eval/heldout_set.jsonl).

How the set was made (2026-12-23): guides drawn at random (seed 20261223) from the current library, leaving out
the two guides of the older golden set. `number`: one random record of a guide's verified requirement table;
`page`: one random page of a guide, whatever its text quality, skipped only when the page holds no rule
(cover, contents, drawing). The questions were written in everyday Arabic before any of them was searched.
Guides are split by hash: `dev` may be used for tuning, `test` only for reporting, so the default output for
`test` is totals only.

    page@k    the exact guide AND page is among the first k results, one result per page as /api/search shows them
    guide@k   the right guide is among them, whatever the page
    MRR@5     mean of 1 / rank of the right page

Run from backend/:  python -m eval.heldout_eval [--split dev|test] [--show]
"""
import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent


def load(split: str | None = None) -> list[dict]:
    rows = [json.loads(l) for l in (HERE / "heldout_set.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if split in (None, r["split"])]


def wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval of a share measured on n questions: how far the number can be trusted."""
    p, d = hits / n, 1 + z * z / n
    c, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def pages_found(question: str, k: int, **kw) -> list[dict]:
    from app.rag.hybrid import search
    from app.rag.versions import searchable_guides
    out, seen = [], set()
    for h in search(question, searchable_guides(), k=k + 6, **kw):
        if (h["guide_id"], h["page"]) not in seen and len(out) < k:
            seen.add((h["guide_id"], h["page"]))
            out.append(h)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="test")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE", help="override a knob of app/rag/hybrid.py")
    ap.add_argument("--show", action="store_true", help="every question with its rank and what came first")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    import app.rag.hybrid as hybrid
    for kv in args.set:
        name, value = kv.split("=")
        setattr(hybrid, name, float(value))
    rows = load(args.split)
    score = {}
    for r in rows:
        e = r["expected"]
        top = pages_found(r["question"], 5)
        rank = next((n for n, h in enumerate(top, 1) if h["guide_id"] == e["guide_id"] and h["page"] in e["pages"]), None)
        grank = next((n for n, h in enumerate(top, 1) if h["guide_id"] == e["guide_id"]), None)
        for kind in (r["kind"], "all"):
            s = score.setdefault(kind, {"n": 0, "page@1": 0, "page@5": 0, "guide@1": 0, "guide@5": 0, "rr": 0.0})
            s["n"] += 1
            s["page@1"] += rank == 1
            s["page@5"] += rank is not None
            s["guide@1"] += grank == 1
            s["guide@5"] += grank is not None
            s["rr"] += 1 / rank if rank else 0
        if args.show:
            print(f"{r['id']} page {rank or '-'} guide {grank or '-'}  {r['question']}  [{e['guide_id']} p{e['pages']}]")
            if rank != 1:
                print("      " + " | ".join(f"{h['guide_id']} p{h['page']}" for h in top))
    for kind, s in sorted(score.items()):
        n = s["n"]
        lo, hi = wilson(s["page@5"], n)
        print(f"{args.split}/{kind:<7} n={n:<3} " + " ".join(f"{m} {s[m]}/{n}={s[m] / n:.0%}" for m in
              ("page@1", "page@5", "guide@1", "guide@5")) + f" MRR {s['rr'] / n:.2f}  (page@5 95% CI {lo:.0%}-{hi:.0%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
