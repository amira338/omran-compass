"""Compare requirements from the guides in force and classify each metric.

The engine is advisory: it never resolves a conflict. It names the stricter value when guides
can be satisfied together, and refers everything else to the competent authority.
"""
from collections import defaultdict
from functools import lru_cache

import yaml

from app.core.config import settings
from app.core.schemas import Finding, GuideScope, Requirement, Verdict


@lru_cache
def load_rules() -> dict:
    return yaml.safe_load(settings.rules_file.read_text(encoding="utf-8"))


def _src(r: Requirement) -> str:
    c = r.citation
    return f"{c.short_name or c.guide_name} ({c.article}، ص{c.printed_page or c.page})"


def _fmt(v: float) -> str:
    return f"{v:g}"


def _op(r: Requirement, kind: str) -> str:
    return r.operator or ("<=" if kind == "max" else ">=")


def classify_metric(metric: str, reqs: list[Requirement]) -> Finding:
    rules = load_rules()
    meta = rules["metrics"].get(metric, {"kind": "max", "label": metric, "unit": ""})
    kind, label, tol = meta["kind"], meta["label"], rules.get("tolerance", 0.001)
    base = {"metric": metric, "label": label, "requirements": reqs}

    # 1. missing / ambiguous values
    unclear = [r for r in reqs if r.ambiguous or r.value is None]
    if unclear:
        return Finding(**base, verdict=Verdict.needs_interpretation,
                       reason="صياغة غير محددة رقمياً أو مشروطة في: " + "، ".join(_src(r) for r in unclear))

    lowers = [r for r in reqs if _op(r, kind) in (">=", "=")]
    uppers = [r for r in reqs if _op(r, kind) in ("<=", "=")]
    lo = max(lowers, key=lambda r: r.value) if lowers else None
    hi = min(uppers, key=lambda r: r.value) if uppers else None
    rng = {"allowed_min": lo.value if lo else None, "allowed_max": hi.value if hi else None}

    # 2. cannot satisfy all guides together
    exacts = [r for r in reqs if _op(r, kind) == "="]
    if len({round(r.value / tol) for r in exacts}) > 1:
        return Finding(**base, **rng, verdict=Verdict.conflicting,
                       reason="قيم ملزمة مختلفة: " + "، ".join(f"{_fmt(r.value)} في {_src(r)}" for r in exacts)
                              + ". لا يمكن الجمع بينها، ويُحال للجهة المختصة.")
    if lo and hi and lo.value > hi.value + tol:
        return Finding(**base, **rng, verdict=Verdict.conflicting,
                       reason=f"الحد الأدنى {_fmt(lo.value)} في {_src(lo)} أعلى من الحد الأعلى "
                              f"{_fmt(hi.value)} في {_src(hi)}. لا يمكن الجمع بينهما، ويُحال للجهة المختصة.")

    governing = hi if kind == "max" else lo
    gov = {"governing_value": governing.value if governing else None,
           "governing_citation": governing.citation if governing else None}

    # 3. special code more permissive than a general guide
    def more_permissive(a: Requirement, b: Requirement) -> bool:
        return a.value > b.value + tol if kind == "max" else a.value < b.value - tol

    side = uppers if kind == "max" else lowers
    # a guide's own records all hold together, so what a guide allows is its strictest one
    own: dict[str, Requirement] = {}
    for r in side:
        g_id = r.citation.guide_id
        if g_id not in own or more_permissive(own[g_id], r):
            own[g_id] = r
    specials = [r for r in own.values() if r.scope == GuideScope.special]
    generals = [r for r in own.values() if r.scope == GuideScope.general]
    for s in specials:
        for g in generals:
            if more_permissive(s, g):
                return Finding(**base, **rng, **gov, verdict=Verdict.needs_interpretation,
                               reason=f"الكود الخاص {_src(s)} يسمح بـ {_fmt(s.value)} وهو أكثر تساهلاً من "
                                      f"{_fmt(g.value)} في الدليل العام {_src(g)}. هل يقيّد الخاصُ العامَ هنا؟ "
                                      f"يُحال للجهة المختصة، والقيمة الأشد ({_fmt(governing.value)}) معروضة استرشادياً.")

    # 3b. a general guide that says its value holds even where the area allows less, and the area does allow less
    for g in generals:
        for s in specials:
            if g.overrides_area and more_permissive(g, s):
                return Finding(**base, **rng, **gov, verdict=Verdict.needs_interpretation,
                               reason=f"{_src(g)} ينص على أن قيمته ({_fmt(g.value)}) تسري حتى لو كان نظام المنطقة أقل، "
                                      f"والكود الخاص {_src(s)} يحدد {_fmt(s.value)}. أيهما يسري؟ "
                                      f"يُحال للجهة المختصة، والقيمة الأشد ({_fmt(governing.value)}) معروضة استرشادياً.")

    # 4. compatible
    if len({round(r.value / tol) for r in reqs}) == 1:
        reason = f"جميع الأدلة السارية تتفق على {_fmt(reqs[0].value)}."
    else:
        reason = (f"القيم مختلفة لكن يمكن الجمع بينها، ويُطبَّق الأشد: {_fmt(governing.value)} من {_src(governing)}."
                  if governing else "القيم متوافقة ضمن النطاق المسموح.")
    return Finding(**base, **rng, **gov, verdict=Verdict.consistent, reason=reason)


def classify(requirements: list[Requirement]) -> list[Finding]:
    by_metric: dict[str, list[Requirement]] = defaultdict(list)
    for r in requirements:
        by_metric[r.metric].append(r)
    return [classify_metric(m, reqs) for m, reqs in by_metric.items()]
