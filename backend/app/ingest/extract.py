"""CLI: run an extractor over the guides that have a PDF and save the candidates.

    python -m app.ingest.extract --method rules
    python -m app.ingest.extract --method llm --guide RCRC-T5.2-v2.0 --pages 9 15 25
"""
import argparse
import json

from app.core.config import ROOT
from app.ingest.versioning import load_registry

OUT_DIR = ROOT / "data/guides/extracted"
RAW_DIR = ROOT / "data/guides/raw"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["rules", "llm"], default="rules")
    ap.add_argument("--guide", nargs="*", help="guide ids (default: all with a PDF)")
    ap.add_argument("--pages", nargs="*", type=int)
    args = ap.parse_args()

    if args.method == "rules":
        from app.ingest.extract_rules import extract_pdf
    else:
        from app.ingest.extract_llm import extract_pdf

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for g in load_registry():
        if not g.file or (args.guide and g.guide_id not in args.guide):
            continue
        pdf = RAW_DIR / g.file
        if not pdf.exists():
            print(f"skip {g.guide_id}: {pdf.name} not downloaded")
            continue
        cands = extract_pdf(pdf, args.pages) if args.method == "llm" else extract_pdf(pdf)
        (OUT_DIR / f"{g.guide_id}.{args.method}.json").write_text(
            json.dumps(cands, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{g.guide_id}: {len(cands)} candidates")


if __name__ == "__main__":
    main()
