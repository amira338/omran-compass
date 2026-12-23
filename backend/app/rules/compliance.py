"""Check a user's PROJECT against the requirements of the guides that apply to its parcel.

Deterministic and rule-based: no language model takes part in any verdict. Every audit sentence is
built from a fixed template. Advisory only: when guides disagree, or applicability is unsure, the
check says so and refers the point to the competent authority. It never picks one guide over another.

Statuses per metric:
  compliant  (متوافق)    the project meets every applicable requirement
  conflict   (متعارض)    the project breaks a requirement that certainly applies, and no other guide sets a
                          more permissive limit in the same direction that might override it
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
           "coverage_ratio", "far", "parking_per_unit", "parking_spaces", "ground_floor_level_m",
           "parcel_area_m2", "street_width_m", "activity_area_m2")
# set by some guides only: not listed as «not checked» when no guide sets them
OCCASIONAL = {"ground_floor_level_m", "parking_spaces", "parcel_area_m2", "street_width_m", "activity_area_m2"}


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
        "ground_floor_level_m": project.ground_floor_level_m,
        "parking_spaces": project.parking_spaces,
        "parcel_area_m2": area,
        "street_width_m": project.street_width_m,
        "activity_area_m2": project.activity_area_m2,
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
    if any(z.get("data_quality") == "declared" for z in zones):
        return True, None  # the user said the parcel is in this area; the notes say the result rests on that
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
        if ok is False and r.exception and certain:
            certain, why = False, r.exception
        rows.append((r, _source(r, g, certain, why, ok, kind)))
    sources = [s for _, s in rows]

    numeric = [(r, s) for r, s in rows if r.value is not None and not r.ambiguous]

    def room(r: Requirement) -> float:  # how far the project is from this limit (negative = beyond it)
        return r.value - value if _op(r, kind) == "<=" else value - r.value

    if value is not None and numeric:
        # the binding limit: the one the project is closest to, or furthest beyond (works for ranges too)
        bind = min(numeric, key=lambda x: room(x[0]))
    else:
        # no project value: show the strictest limit on the side the metric is about
        side = [(r, s) for r, s in numeric if _op(r, kind) in (("<=", "=") if kind == "max" else (">=", "="))] or numeric
        bind = (min if kind == "max" else max)(side, key=lambda x: x[0].value) if side else None
    limit = bind[0].value if bind else None
    op = _op(bind[0], kind) if bind else None
    margin = round(room(bind[0]), 2) if (bind and value is not None) else None

    # guides whose limits cannot all be met at once (a lower bound above an upper bound)
    lows = [s for _, s in numeric if s["operator"] in (">=", "=")]
    highs = [s for _, s in numeric if s["operator"] in ("<=", "=")]
    lo = max(lows, key=lambda s: s["value"]) if lows else None
    hi = min(highs, key=lambda s: s["value"]) if highs else None
    clash = (f" تنبيه: الحد الأدنى {_fmt(lo['value'])}{u} في {_cite(lo)} أعلى من الحد الأعلى {_fmt(hi['value'])}{u} "
             f"في {_cite(hi)}، فلا يمكن تحقيقهما معاً. {REFER}") if lo and hi and lo["value"] > hi["value"] + tol else ""

    def result(status: str, audit: str) -> CheckResult:
        if clash:  # guides that cannot be met together: whatever the value, it is referred
            status, audit = "uncertain", audit + clash
        return CheckResult(metric=metric, label=label, unit=unit, project_value=None if value is None else round(value, 2),
                           limit=limit, operator=op, margin=margin, status=status, status_ar=STATUS_AR[status],
                           audit=audit, sources=sources)

    if value is None:
        need = "مساحة القطعة" if metric in ("coverage_ratio", "far", "parcel_area_m2") else label
        return result("uncertain", f"لا يمكن الفحص: {need} غير متوفر في بيانات المشروع. "
                                   f"الاشتراطات السارية: " + "، ".join(
                                       f"{_limit_words(s['operator'], s['value'], unit) if s['value'] is not None else 'قيمة مشروطة'} "
                                       f"في {_cite(s)}" for s in sources) + ".")

    unresolved = [s for r, s in rows if r.value is None or r.ambiguous]
    fails = [s for s in sources if s["passes"] is False]
    distinct = sorted({(s["operator"], s["value"]) for _, s in numeric}, key=lambda x: x[1])

    # 1. meets every requirement, each with a number
    if not fails and not unresolved:
        txt = (f"قيمة مشروعك {_fmt(value)}{u} تحقق {'كل الاشتراطات' if len(sources) > 1 else 'الاشتراط'}: "
               + "، ".join(f"{_limit_words(s['operator'], s['value'], unit)} في {_cite(s)}" for s in sources) + ".")
        if len(distinct) > 1:
            txt += f" الأدلة مختلفة في القيمة، ومشروعك يحقق الأشد منها ({_fmt(limit)}{u})."
        txt += f" الهامش المتبقي {_fmt(margin)}{u}."
        return result("compliant", txt)

    # 2. breaks a limit that certainly applies, and no other guide sets a more permissive limit in the
    #    same direction (which might override it): a plain violation
    def overridden(f: dict) -> list[dict]:
        return [s for s in sources if s["guide_id"] != f["guide_id"] and s["operator"] == f["operator"]
                and s["passes"] is not False]
    hard = [f for f in fails if f["applies_certainly"] and not overridden(f)]
    if hard:
        txt = (f"قيمة مشروعك {_fmt(value)}{u} تخالف "
               + "، ".join(f"«{_limit_words(s['operator'], s['value'], unit)}» في {_cite(s)}" for s in fails)
               + f"، بفارق {_fmt(abs(margin))}{u}.")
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
    split = [(f, o) for f in fails if f["applies_certainly"] for o in overridden(f) if o["passes"]]
    if split:
        why.append("الأدلة السارية تختلف في الحد، ومشروعك يحقق بعضها دون بعض: "
                   + "، ".join(f"يخالف «{_limit_words(f['operator'], f['value'], unit)}» في {_cite(f)} "
                               f"ويحقق «{_limit_words(o['operator'], o['value'], unit)}» في {_cite(o)}" for f, o in split)
                   + ". لا يختار الفحص بين الدليلين")
    if not why:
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
            if m not in done and m not in OCCASIONAL]


# --- what-if: the same check on two versions of a project ------------------------------------

RANK = {"conflict": 0, "uncertain": 1, "compliant": 2}
CHANGE_AR = {"better": "تحسّن", "worse": "ساء", "same": "بدون تغيير"}


def compare(before: list[CheckResult], after: list[CheckResult]) -> list[dict]:
    """Per metric: status and value before and after. A metric checked on one side only is compared
    as «not checked» on the other (this happens when the land use changes)."""
    b = {r.metric: r for r in before}
    a = {r.metric: r for r in after}
    out = []
    for m in [x for x in METRICS if x in b or x in a]:
        rb, ra = b.get(m), a.get(m)
        sb, sa = (rb.status if rb else None), (ra.status if ra else None)
        if sb == sa:
            change = "same"
        elif sb is None or sa is None:
            change = "better" if sb == "conflict" else "worse" if sa == "conflict" else "same"
        else:
            change = "better" if RANK[sa] > RANK[sb] else "worse" if RANK[sa] < RANK[sb] else "same"
        vb, va = (rb.project_value if rb else None), (ra.project_value if ra else None)
        r = ra or rb
        out.append({"metric": m, "label": r.label, "unit": r.unit,
                    "status_before": sb, "status_after": sa,
                    "value_before": vb, "value_after": va,
                    "value_change": round(va - vb, 2) if va is not None and vb is not None else None,
                    "change": change, "change_ar": CHANGE_AR[change]})
    return out


def _count(n: int, one: str, two: str, few: str, many: str) -> str:
    if n == 1:
        return one
    if n == 2:
        return two
    return f"{n} {few if 3 <= n <= 10 else many}"


def diff_summary(diff: list[dict]) -> str:
    """One Arabic sentence, from a fixed template: conflicts the variant resolves or adds."""
    resolved = sum(1 for d in diff if d["status_before"] == "conflict" and d["status_after"] != "conflict")
    added = sum(1 for d in diff if d["status_after"] == "conflict" and d["status_before"] != "conflict")
    parts = []
    if resolved:
        parts.append("يحل " + _count(resolved, "تعارضًا واحدًا", "تعارضين", "تعارضات", "تعارضًا"))
    if added:
        parts.append(("ويضيف " if resolved else "يضيف ")
                     + _count(added, "واحدًا" if resolved else "تعارضًا واحدًا", "اثنين" if resolved else "تعارضين",
                              "تعارضات", "تعارضًا"))
    if not parts:
        changed = sum(1 for d in diff if d["change"] != "same")
        return ("البديل لا يغيّر عدد التعارضات" + (f"، ويغيّر حالة {_count(changed, 'بند واحد', 'بندين', 'بنود', 'بندًا')}."
                                                    if changed else "، ولا يغيّر حالة أي بند."))
    return "البديل " + " ".join(parts) + "."


def summary(results: list[CheckResult]) -> dict:
    counts = {k: 0 for k in STATUS_AR}
    for r in results:
        counts[r.status] += 1
    return {**counts, "total": len(results)}
