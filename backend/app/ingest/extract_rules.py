"""Baseline extractor: keyword + number windows over normalized page text. No LLM.

It proposes candidates for each metric with page numbers. Precision is expected to be low on
the designed (infographic) RCRC pages and near zero on the garbled MoMAH text: it is the floor
the LLM extractor has to beat.
"""
import re

from app.ingest.normalize import normalize

METRIC_PATTERNS = {
    "setback_front_m": r"ارتداد\s*أمامي|الارتداد\s*الأمامي",
    "setback_rear_m": r"ارتداد\s*خلفي|الارتداد\s*الخلفي",
    "setback_side_m": r"ارتداد\s*جانبي|الارتداد\s*الجانبي",
    "coverage_ratio": r"نسبة\s*(?:تغطية|البناء)|لنسبة\s*تغطية",
    "parking_per_unit": r"موقف.{0,30}لكل\s*وحدة|لكل\s*وحدة.{0,30}موقف",
    "ground_floor_level_m": r"منسوب\s*الدور\s*الأرضي|أرضية\s*الدور\s*الأرضي",
    "floors": r"عدد\s*الأدوار",
}
NUM = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(%)?")
WINDOW = 2  # lines after the keyword line


def _operator(ctx: str) -> str | None:
    if re.search(r"حد\s*أدنى|لا\s*يقل|لا\s*تقل", ctx):
        return ">="
    if re.search(r"حد\s*أقصى|لا\s*يزيد|لا\s*تزيد|الأقصى", ctx):
        return "<="
    return None


def _plausible(metric: str, value: float, pct: bool) -> bool:
    if metric == "coverage_ratio":
        return pct and 10 <= value <= 100
    if metric == "floors":
        return 1 <= value <= 30
    if metric == "parking_per_unit":
        return 0.5 <= value <= 4
    if metric == "ground_floor_level_m":
        return 0 < value <= 2
    return 0.5 <= value <= 30 and not pct  # setbacks


def extract_page(text: str, page: int) -> list[dict]:
    lines = [l.strip() for l in normalize(text).splitlines() if l.strip()]
    out = []
    for i, line in enumerate(lines):
        for metric, pat in METRIC_PATTERNS.items():
            if not re.search(pat, line):
                continue
            ctx = " ".join(lines[i:i + WINDOW + 1])
            for m in NUM.finditer(ctx):
                v, pct = float(m.group(1)), bool(m.group(2))
                if _plausible(metric, v, pct):
                    out.append({"metric": metric, "value": v, "operator": _operator(ctx),
                                "page": page, "snippet": ctx[:160], "method": "rules"})
    seen, uniq = set(), []
    for c in out:
        k = (c["metric"], c["value"], c["page"])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def extract_pdf(pdf_path) -> list[dict]:
    import pymupdf

    with pymupdf.open(pdf_path) as doc:
        return [c for i, pg in enumerate(doc, 1) for c in extract_page(pg.get_text(), i)]
