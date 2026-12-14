"""Check a user's PROJECT against the requirements of the guides that apply to its parcel.

Deterministic and rule-based: no language model takes part in any verdict. Every audit sentence is
built from a fixed template. Advisory only: when guides disagree, or applicability is unsure, the
check says so and refers the point to the competent authority. It never picks one guide over another.

Statuses per metric:
  compliant  (متوافق)    the project meets every applicable requirement
  conflict   (متعارض)    the project breaks every applicable requirement, and at least one of them certainly applies
  uncertain  (غير مؤكد)  anything else: a missing input, an unevaluated condition, a zone boundary that is
                          approximate or splits the parcel, or guides whose limits the project meets only in part
"""
from dataclasses import dataclass, field

from app.core.schemas import Guide, ProjectInput, Requirement
from app.rules.engine import load_rules

DISCLAIMER = "تقرير استرشادي وليس قرارًا رسميًا. لا يحسم التعارض بين الأدلة بل يحيله للجهة المختصة، ولا تُحفظ أي بيانات."
REFER = "يُحال للجهة المختصة."
STATUS_AR = {"compliant": "متوافق", "conflict": "متعارض", "uncertain": "غير مؤكد"}
FULL_OVERLAP_PCT = 99.9

# order of the cards; FAR appears only when a guide sets it
METRICS = ("height_m", "floors", "setback_front_m", "setback_side_m", "setback_rear_m",
           "coverage_ratio", "far", "parking_per_unit", "ground_floor_level_m")


@dataclass
class CheckResult:
    metric: str
    label: str
    unit: str
    project_value: float | None
    limit: float | None  # strictest numeric limit among the applicable requirements
    operator: str | None  # "<=" or ">="
    margin: float | None  # room left before the limit (negative = beyond it)
    status: str
    status_ar: str
    audit: str
    sources: list[dict] = field(default_factory=list)


def _fmt(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{round(v, 2):g}"


def _op(r: Requirement, kind: str) -> str:
    return r.operator or ("<=" if kind == "max" else ">=")


def _passes(value: float, r: Requirement, kind: str, tol: float) -> bool:
    op = _op(r, kind)
    if op == "<=":
        return value <= r.value + tol
    if op == ">=":
        return value >= r.value - tol
    return abs(value - r.value) <= tol


def project_values(project: ProjectInput, parcel_area_m2: float | None) -> dict[str, float | None]:
    area = parcel_area_m2 or None
    return {
        "height_m": project.building_height_m,
        "floors": project.floors,
        "setback_front_m": project.setbacks_m.front,
        "setback_side_m": project.setbacks_m.side,
        "setback_rear_m": project.setbacks_m.rear,
        "coverage_ratio": 100 * project.built_footprint_m2 / area if area else None,
        "far": project.total_floor_area_m2 / area if area else None,
        "parking_per_unit": project.parking_per_unit,
        "ground_floor_level_m": None,  # not asked in the project form yet
    }


def applicability(guide: Guide | None, parcel_info: dict) -> tuple[bool, str | None]:
    """Whether the guide certainly applies to this parcel, and why not when it may not.
    City-wide guides apply anywhere in the accepted Riyadh area. A zone guide applies with certainty
    only when its zone boundary is official and covers the whole parcel."""
    if guide is None or not guide.zone_ids:
        return True, None
    zones = [z for z in parcel_info.get("zones", []) if z["zone_id"] in guide.zone_ids]
    if not zones:
        return False, f"القطعة لا تقع في نطاق {guide.short_name or guide.name}"
    z = max(zones, key=lambda z: z["overlap_pct"])
    if z["overlap_pct"] < FULL_OVERLAP_PCT:
        return False, f"القطعة على حدود نطاق «{z['name']}» ({_fmt(z['overlap_pct'])}٪ منها داخله)"
    if z.get("data_quality") != "official":
        return False, f"حدود نطاق «{z['name']}» تقريبية وليست طبقة رسمية"
    return True, None


def _source(r: Requirement, guide: Guide | None, certain: bool, why: str | None, ok: bool | None, kind: str) -> dict:
    c = r.citation
    return {
        "guide_id": c.guide_id,
        "guide_name": c.short_name or c.guide_name,
        "version": r.version or (guide.version if guide else None),
        "issuing_authority": r.issuing_authority,
        "article": c.article,
        "page": c.page,
        "printed_page": c.printed_page,
        "url": guide.source_url if guide else None,
        "value": r.value,
        "operator": _op(r, kind),
        "applies_to": [p.value for p in r.applies_to] if r.applies_to else None,
        "condition": r.condition,
        "note": r.note,
        "applies_certainly": certain,
        "applicability_note": why,
        "passes": ok,
    }


def _cite(s: dict) -> str:
    page = s["printed_page"] or s["page"]
    return f"{s['guide_name']} ({s['article']}، ص{page})"


def _limit_words(op: str, value: float, unit: str) -> str:
    word = {"<=": "لا يزيد على", ">=": "لا يقل عن"}.get(op, "يساوي")
    return f"{word} {_fmt(value)}{(' ' + unit) if unit else ''}"


def check_metric(metric: str, value: float | None, reqs: list[Requirement],
                 guides: dict[str, Guide], parcel_info: dict) -> CheckResult:
    rules = load_rules()
    meta = rules["metrics"][metric]
    kind, label, unit, tol = meta["kind"], meta["label"], meta["unit"], rules.get("tolerance", 0.001)
    u = f" {unit}" if unit else ""

    rows = []  # (requirement, source dict)
    for r in reqs:
        g = guides.get(r.citation.guide_id)
        certain, why = applicability(g, parcel_info)
        ok = None if (value is None or r.value is None or r.ambiguous) else _passes(value, r, kind, tol)
        rows.append((r, _source(r, g, certain, why, ok, kind)))
    sources = [s for _, s in rows]

    numeric = [(r, s) for r, s in rows if r.value is not None and not r.ambiguous]
    # strictest numeric limit on the side the metric is about (upper for max, lower for min)
    side = [(r, s) for r, s in numeric if _op(r, kind) in (("<=", "=") if kind == "max" else (">=", "="))] or numeric
    strict = (min if kind == "max" else max)(side, key=lambda x: x[0].value) if side else None
    limit = strict[0].value if strict else None
    op = _op(strict[0], kind) if strict else None
    margin = None
    if value is not None and limit is not None:
        margin = round(limit - value if op == "<=" else value - limit, 2)

    # guides whose limits cannot all be met at once (a lower bound above an upper bound)
    lows = [s for _, s in numeric if s["operator"] in (">=", "=")]
    highs = [s for _, s in numeric if s["operator"] in ("<=", "=")]
    lo = max(lows, key=lambda s: s["value"]) if lows else None
    hi = min(highs, key=lambda s: s["value"]) if highs else None
    clash = (f" تنبيه: الحد الأدنى {_fmt(lo['value'])}{u} في {_cite(lo)} أعلى من الحد الأعلى {_fmt(hi['value'])}{u} "
             f"في {_cite(hi)}، فلا يمكن تحقيقهما معاً. {REFER}") if lo and hi and lo["value"] > hi["value"] + tol else ""

    def result(status: str, audit: str) -> CheckResult:
        if clash:  # never "compliant" when the guides themselves cannot be met together
            status, audit = ("conflict" if status == "conflict" else "uncertain"), audit + clash
        return CheckResult(metric=metric, label=label, unit=unit, project_value=None if value is None else round(value, 2),
                           limit=limit, operator=op, margin=margin, status=status, status_ar=STATUS_AR[status],
                           audit=audit, sources=sources)

    if value is None:
        need = "مساحة القطعة" if metric in ("coverage_ratio", "far") else label
        return result("uncertain", f"لا يمكن الفحص: {need} غير متوفر في بيانات المشروع. "
                                   f"الاشتراطات السارية: " + "، ".join(
                                       f"{_limit_words(s['operator'], s['value'], unit) if s['value'] is not None else 'قيمة مشروطة'} "
                                       f"في {_cite(s)}" for s in sources) + ".")

    unresolved = [s for r, s in rows if r.value is None or r.ambiguous]
    fails = [s for s in sources if s["passes"] is False]
    passes = [s for s in sources if s["passes"] is True]
    unsure = [s for s in sources if not s["applies_certainly"]]
    distinct = sorted({(s["operator"], s["value"]) for _, s in numeric}, key=lambda x: x[1])

    # 1. meets every requirement, each with a number
    if not fails and not unresolved:
        txt = (f"قيمة مشروعك {_fmt(value)}{u} تحقق {'كل الاشتراطات' if len(sources) > 1 else 'الاشتراط'}: "
               + "، ".join(f"{_limit_words(s['operator'], s['value'], unit)} في {_cite(s)}" for s in sources) + ".")
        if len(distinct) > 1:
            txt += f" الأدلة مختلفة في القيمة، ومشروعك يحقق الأشد منها ({_fmt(limit)}{u})."
        txt += f" الهامش المتبقي {_fmt(margin)}{u}."
        return result("compliant", txt)

    # 2. breaks every requirement, each with a number, and at least one of them certainly applies
    #    (whether or not the others apply, the project is beyond a limit that does)
    if fails and len(fails) == len(sources) and len(unsure) < len(sources):
        txt = (f"قيمة مشروعك {_fmt(value)}{u} تخالف "
               + "، ".join(f"«{_limit_words(s['operator'], s['value'], unit)}» في {_cite(s)}" for s in fails)
               + f"، بفارق {_fmt(abs(margin))}{u} عن الحد الأشد.")
        return result("conflict", txt)

    # 3. anything else is referred, with every reason that applies
    why = []
    if unresolved:
        why.append("اشتراط مشروط بمدخل غير متوفر أو صياغة غير محددة رقمياً: "
                   + "، ".join(f"{_cite(s)} ({s['note'] or s['condition'] or 'بدون قيمة'})" for s in unresolved))
    unsure_fails = [s for s in fails if not s["applies_certainly"]]
    if unsure_fails:
        why.append("مشروعك يخالف اشتراطاً قد لا ينطبق على القطعة: "
                   + "، ".join(f"«{_limit_words(s['operator'], s['value'], unit)}» في {_cite(s)}، لأن {s['applicability_note']}"
                               for s in unsure_fails))
    if fails and passes:
        why.append("الأدلة السارية تختلف في الحد، ومشروعك يحقق بعضها دون بعض: "
                   + "، ".join(f"{'يحقق' if s['passes'] else 'يخالف'} «{_limit_words(s['operator'], s['value'], unit)}» في {_cite(s)}"
                               for s in sources if s["passes"] is not None)
                   + ". لا يختار الفحص بين الدليلين")
    if not why:  # fails only, some of which apply uncertainly, already covered; keep a safe fallback
        why.append("تعذّر الحكم بيقين على هذا البند")
    return result("uncertain", f"قيمة مشروعك {_fmt(value)}{u}. " + "؛ ".join(why) + ". " + REFER)


def check(project: ProjectInput, parcel_info: dict, requirements: list[Requirement],
          guides: list[Guide] | None = None) -> list[CheckResult]:
    """Pure function: compare the project with the requirements that apply to its land use and parcel."""
    by_id = {g.guide_id: g for g in (guides or [])}
    values = project_values(project, parcel_info.get("area_m2"))
    known = load_rules()["metrics"]
    out = []
    for metric in METRICS:
        reqs = [r for r in requirements if r.metric == metric
                and (r.applies_to is None or project.land_use in r.applies_to)]
        if not reqs or metric not in known:
            continue
        out.append(check_metric(metric, values.get(metric), reqs, by_id, parcel_info))
    return out


def not_covered(results: list[CheckResult]) -> list[dict]:
    """Metrics the project has but no applicable guide sets, so they were not checked."""
    labels = load_rules()["metrics"]
    done = {r.metric for r in results}
    return [{"metric": m, "label": labels[m]["label"]} for m in METRICS
            if m not in done and m != "ground_floor_level_m"]


def summary(results: list[CheckResult]) -> dict:
    counts = {k: 0 for k in STATUS_AR}
    for r in results:
        counts[r.status] += 1
    return {**counts, "total": len(results)}
