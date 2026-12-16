"""Score extracted candidates against the verified requirement tables.

A verified record is found when a candidate has the same metric, the same page and a matching
value (for formula records, any constant in the formula). Reports per guide:
  recall    = verified records found / verified records
  precision = candidates that match a verified record / candidates
Usage (from backend/): python eval/eval_extraction.py [rules|llm]
"""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REQ_DIR, EXT_DIR = ROOT / "data/guides/requirements", ROOT / "data/guides/extracted"


def values(rec):
    if "value" in rec:
        return {float(rec["value"])}
    return {float(x) for x in re.findall(r"\d+(?:\.\d+)?", rec["value_expr"])}


def score(method: str):
    rows = []
    for vf in sorted(REQ_DIR.glob("*.yaml")):
        gid = vf.stem
        verified = yaml.safe_load(vf.read_text(encoding="utf-8"))["requirements"]
        ef = EXT_DIR / f"{gid}.{method}.json"
        if not ef.exists():
            rows.append((gid, None, None, len(verified), 0))
            continue
        cands = json.loads(ef.read_text(encoding="utf-8"))

        def match(c, r):
            return (c["metric"] == r["metric"] and c["page"] == r["citation"]["page"]
                    and c.get("value") is not None and any(abs(c["value"] - v) < 1e-6 for v in values(r)))

        found = sum(any(match(c, r) for c in cands) for r in verified)
        good = sum(any(match(c, r) for r in verified) for c in cands)
        rows.append((gid, found / len(verified), good / len(cands) if cands else 0.0, len(verified), len(cands)))
    return rows


if __name__ == "__main__":
    method = sys.argv[1] if len(sys.argv) > 1 else "rules"
    print(f"method={method}")
    print(f"{'guide':<18}{'recall':>8}{'precision':>11}{'verified':>10}{'candidates':>12}")
    for gid, rec, prec, nv, nc in score(method):
        if rec is None:
            print(f"{gid:<18}{'-':>8}{'-':>11}{nv:>10}{'not run':>12}")
        else:
            print(f"{gid:<18}{rec:>8.0%}{prec:>11.0%}{nv:>10}{nc:>12}")
