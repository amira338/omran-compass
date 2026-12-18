"""Evaluation of «اسأل البوصلة» (app/rag/ask.py) on ask_cases.jsonl: 10 Arabic questions.

7 questions about the guides, answers known from the verified requirement tables (guide, PDF page, value),
1 off-topic (out_of_scope), 1 the guides cannot answer (not_found), 1 about using the platform (faq).

    status      the answer has the expected status (and source «faq» for the platform question)
    hit         the expected guide AND page are among the citations
    value       the expected number is in the answer text
    cited value the expected number is in a cited passage of the expected guide and page (the citation backs it)
    conflict    the expected conflict is detected (or none is reported when none is expected)

Run from backend/:  python eval/ask_eval.py [--mode extractive|llm|both]
"llm" uses the configured provider (LLM_PROVIDER in .env); without one it is the same as extractive.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))  # backend/


def load():
    return [json.loads(l) for l in (HERE / "ask_cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def score(case: dict, r: dict) -> dict:
    from app.rag.ask import numbers
    exp = case["expected"]
    out = {"status": r["status"] == exp["status"] and (exp.get("source") is None or r["source"] == exp["source"])}
    if "guide_id" in exp:
        on_page = [c for c in r["citations"] if c["guide_id"] == exp["guide_id"] and c["page"] == exp["page"]]
        out["hit"] = bool(on_page)
        out["value"] = float(exp["value"]) in numbers(r["answer_md"])
        out["cited_value"] = any(float(exp["value"]) in numbers(c["quote"]) for c in on_page)
        found = {c["metric"] for c in r["conflicts"]}
        out["conflict"] = (exp["conflict"] in found) if exp["conflict"] else not found
    return out


def run(mode: str) -> None:
    from app.rag.ask import answer
    cases = load()
    rows, tot = [], {}
    for case in cases:
        kw = {} if mode == "llm" else {"provider": None}
        r = answer(case["question"], case.get("scope_guide_ids"), **kw)
        s = score(case, r)
        for k, v in s.items():
            tot.setdefault(k, []).append(v)
        rows.append((case["id"], r["status"], r["source"], s))
    print(f"\n=== mode: {mode} ===")
    for cid, status, source, s in rows:
        marks = " ".join(f"{k}={'✓' if v else '✗'}" for k, v in s.items())
        print(f"  {cid} {status:<12} {source:<10} {marks}")
    for k, v in tot.items():
        print(f"{k:<12} {sum(v)}/{len(v)} = {sum(v) / len(v):.0%}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["extractive", "llm", "both"], default="both")
    a = ap.parse_args()
    for m in (["extractive", "llm"] if a.mode == "both" else [a.mode]):
        run(m)
