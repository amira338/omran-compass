"""Evaluation: golden-set answer accuracy, citation accuracy (guide+article+page), conflict detection."""
import json
from pathlib import Path

HERE = Path(__file__).parent


def load(name):
    return [json.loads(l) for l in (HERE / name).read_text(encoding="utf-8").splitlines() if l.strip()]


def citation_match(pred: dict, exp: dict) -> bool:
    return all(pred.get(k) == exp.get(k) for k in ("guide_id", "article", "page"))


if __name__ == "__main__":
    golden, conflicts = load("golden_set.jsonl"), load("conflict_cases.jsonl")
    print(f"golden questions: {len(golden)} | conflict cases: {len(conflicts)}")
    # TODO: call /api/analyze for each case and compute metrics
