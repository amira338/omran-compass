"""Citations of «اسأل البوصلة» on the held-out questions (eval/heldout_set.jsonl): what each answer states, next to
the passage it cites, for a person to judge. Nothing here grades itself.

Run from backend/:  python -m eval.citation_eval --split test --out answers.json [--mode extractive|llm]
                    python -m eval.citation_eval --score judged.json

--out writes one entry per question with its citations. The judge fills, per question, `answers` (true when the
answer gives what was asked, false when it does not, null when it declined) and, per citation, `supports` (true when
the cited page says what the answer says it does) and --score adds them up.
"""
import argparse
import json
import sys
import time
from pathlib import Path

from eval.heldout_eval import load, wilson


def collect(split: str, mode: str, pause: float) -> list[dict]:
    from app.rag.ask import answer
    out = []
    for r in load(split):
        a = answer(r["question"], **({} if mode == "llm" else {"provider": None}))
        e = r["expected"]
        out.append({"id": r["id"], "question": r["question"], "expected": e, "status": a["status"],
                    "source": a["source"], "answer": a["answer_md"], "answers": None,
                    "right_page_cited": any(c["guide_id"] == e["guide_id"] and c["page"] in e["pages"]
                                            for c in a["citations"]),
                    "conflicts": [c["metric"] + ": " + "، ".join(sorted({i["guide_id"] for i in c["items"]}))
                                  for c in a["conflicts"]],
                    "citations": [{"guide_id": c["guide_id"], "version": c["version"], "clause": c["clause"],
                                   "page": c["page"], "kind": c["kind"], "quote": c["quote"], "supports": None}
                                  for c in a["citations"]],
                    "why": a["trail"]["steps"][-1]})
        if mode == "llm":
            time.sleep(pause)  # free-tier limits
    return out


def share(label: str, hits: int, n: int) -> None:
    if n:
        lo, hi = wilson(hits, n)
        print(f"{label:<44} {hits}/{n} = {hits / n:.0%}  (95% CI {lo:.0%}-{hi:.0%})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], default="test")
    ap.add_argument("--mode", choices=["extractive", "llm"], default="llm")
    ap.add_argument("--pause", type=float, default=5)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--score", type=Path)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.score:
        rows = json.loads(args.score.read_text(encoding="utf-8"))
        answered = [r for r in rows if r["status"] == "answered"]
        cites = [c for r in answered for c in r["citations"] if c["supports"] is not None]
        share("citations that support the answer", sum(c["supports"] for c in cites), len(cites))
        share("answered questions with the right answer", sum(bool(r["answers"]) for r in answered), len(answered))
        share("all questions with the right answer", sum(bool(r["answers"]) for r in answered), len(rows))
        share("right page among the citations", sum(r["right_page_cited"] for r in rows), len(rows))
        print(f"declined («لم أجد»): {len(rows) - len(answered)} of {len(rows)}")
        return 0
    rows = collect(args.split, args.mode, args.pause)
    args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(r["id"], r["status"], r["source"], "right page" if r["right_page_cited"] else "-", "|", r["why"][:120])
    return 0


if __name__ == "__main__":
    sys.exit(main())
