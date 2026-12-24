"""The register of differences between guides, over the whole library instead of a few demo parcels.

Every general or activity guide in force is compared with every area code in force, on the uses that the area code
itself names as allowed (data/guides/area_uses.json, each with its page). The verdict is the agent's own
(rules/engine.py) on a set of typical projects, since many numbers depend on the street width or the kind of
building. Nothing is resolved here: a conflict is listed with both sides' own words on precedence.

A parcel lies in one special area at most, so two area codes are never compared with each other.
"""
import json
from functools import lru_cache
from itertools import product

from app.core.config import settings
from app.core.schemas import Finding, Guide, GuideScope, ProjectType, Requirement, Verdict
from app.ingest.activities import labels
from app.ingest.requirements_store import requirements_for, rule_inputs
from app.ingest.versioning import for_project, guides_in_force
from app.rules.engine import classify_metric, load_rules

# limits on the building itself. The rest depends on the size of a made-up project (total parking), or sets which land
# suits the use (land area, street width, activity area).
METRICS = ("floors", "height_m", "coverage_ratio", "setback_front_m", "setback_side_m", "setback_rear_m",
           "parking_per_unit", "ground_floor_level_m")
BUILDINGS = {"villa": "فيلا", "apartment": "عمارة سكنية"}
PROGRAMS = {"RCRC-WH": "وادي حنيفة", "RCRC-RUC": "الكود العمراني لمدينة الرياض (الفلل)", "SBD": "المسار الرياضي"}
CLASSES = {Verdict.conflicting: "ref", Verdict.needs_interpretation: "warn", Verdict.consistent: "ok"}
RANK = ["ref", "warn", "ok"]

# typical projects. `text` says which one the result needs, when it does not hold for all of them
INPUTS = {
    "street_width_m": ((20, "شارع 20م"), (40, "شارع 40م")),
    "unit_area_m2": ((100, "شقة 100م²"), (150, "شقة 150م²")),
    "has_courtyard": ((False, "بلا فناء داخلي"), (True, "مع فناء داخلي")),
    "parcel_area_m2": ((400, "أرض 400م²"), (1000, "أرض 1000م²"), (25000, "أرض 25000م²")),
}


def _uses_file():
    return settings.guides_registry.parent / "area_uses.json"


def _program(g: Guide) -> str:
    return next((name for prefix, name in PROGRAMS.items() if g.guide_id.startswith(prefix)), g.issuing_authority)


def _cases(use: str):
    """(project type, inputs, the name of each input's value) for each typical project of this use."""
    types = {"villa": [ProjectType.residential], "apartment": [ProjectType.residential, ProjectType.mixed]}.get(
        use, [ProjectType.commercial, ProjectType.mixed])
    for t, combo in product(types, product(*INPUTS.values())):
        given = {k: v for k, (v, _) in zip(INPUTS, combo)}
        activity = use if use not in BUILDINGS else None
        # floors and units only tell the guides which building this is: a villa of two floors, a block of four
        given |= {"villa": {"building_type": "villa", "floors": 2, "units_count": 1},
                  "apartment": {"building_type": "apartment", "floors": 4, "units_count": 12}}.get(use, {})
        names = {k: text for k, (_, text) in zip(INPUTS, combo)} | {"type": f"مشروع {TYPE_WORDS[t]}"}
        yield t, activity, rule_inputs(t, activity=activity, **given), names


TYPE_WORDS = {ProjectType.residential: "سكني", ProjectType.commercial: "تجاري", ProjectType.mixed: "مختلط"}


def _numbers(g: Guide, t: ProjectType, inputs: dict) -> dict[str, list[Requirement]]:
    out: dict[str, list[Requirement]] = {}
    for r in requirements_for(g, t, inputs)[0]:
        if r.value is not None:
            out.setdefault(r.metric, []).append(r)
    return out


def _side(reqs: list[Requirement]) -> list[dict]:
    return [{"operator": r.operator, "value": r.value, "note": r.note, "exception": r.exception,
             "article": r.citation.article, "page": r.citation.page, "printed_page": r.citation.printed_page}
            for r in reqs]


def _differs(f: Finding) -> bool:
    return CLASSES[f.verdict] != "ok" or len({(r.operator, r.value) for r in f.requirements}) > 1


def _needs(worst: list[dict], every: list[dict]) -> str | None:
    """The inputs the result depends on, in words: those with a value under which it never happens."""
    out = []
    for k in every[0]:
        seen, all_ = {n[k] for n in worst}, {n[k] for n in every}
        if seen != all_:
            out.append(" أو ".join(sorted(seen)))
    return "، ".join(out) or None


def _compare(general: Guide, area: Guide, use: str) -> list[dict]:
    """One entry per limit both guides set for this use: the worst result over the typical projects."""
    found: dict[str, list[tuple[Finding, dict, list, list]]] = {}
    for t, activity, inputs, names in _cases(use):
        if not (for_project(general, t, activity) and for_project(area, t, activity)):
            continue
        b_all = _numbers(area, t, inputs)
        if any(r.operator == ">=" and r.value > inputs["parcel_area_m2"] for r in b_all.get("parcel_area_m2", [])):
            continue  # the area code does not allow building on land this small
        a_all = _numbers(general, t, inputs)
        for m in METRICS:
            if m in a_all and m in b_all:
                found.setdefault(m, []).append((classify_metric(m, a_all[m] + b_all[m]), names, a_all[m], b_all[m]))
    out = []
    for m, cases in found.items():
        worst_cls = min((CLASSES[f.verdict] for f, *_ in cases), key=RANK.index)
        worst = [c for c in cases if CLASSES[c[0].verdict] == worst_cls and _differs(c[0])]
        if not worst:
            continue
        f, _, a, b = worst[0]
        # the inputs that change nothing but the numbers are not «needed»: only this same result counts
        same = [c for c in worst if [(r.operator, r.value) for r in c[2] + c[3]] == [(r.operator, r.value) for r in a + b]]
        out.append({"cls": worst_cls, "metric": m, "reason": f.reason, "a": a, "b": b,
                    "needs": _needs([c[1] for c in same], [c[1] for c in cases])})
    return out


def build() -> dict:
    guides = guides_in_force()
    uses = json.loads(_uses_file().read_text(encoding="utf-8"))
    names = BUILDINGS | labels()
    areas = [g for g in guides if g.guide_id in uses]
    general = [g for g in guides if g.scope == GuideScope.general and not g.zone_ids]
    metrics = load_rules()["metrics"]
    rows: dict[tuple, dict] = {}
    compared = set()
    for g, area in product(general, areas):
        for use in uses[area.guide_id]["uses"]:
            if (use in BUILDINGS) == bool(g.activities) or (g.activities and use not in g.activities):
                continue  # a building guide speaks of buildings, an activity guide of its own activities
            for d in _compare(g, area, use):
                compared |= {g.guide_id, area.guide_id}
                a = _side(d["a"])
                key = (d["cls"], d["metric"], g.guide_id, _program(area), json.dumps(a, ensure_ascii=False), d["needs"])
                row = rows.setdefault(key, {
                    "cls": d["cls"], "metric": d["metric"], "label": metrics[d["metric"]]["label"],
                    "unit": metrics[d["metric"]]["unit"], "uses": [], "needs": d["needs"], "reason": d["reason"],
                    "program": _program(area), "authority": area.issuing_authority,
                    "general": {"guide_id": g.guide_id, "name": g.short_name or g.name, "limits": a},
                    "areas": []})
                if names[use] not in row["uses"]:
                    row["uses"].append(names[use])
                entry = {"guide_id": area.guide_id, "name": area.short_name or area.name, "limits": _side(d["b"])}
                if entry not in row["areas"]:
                    row["areas"].append(entry)
    out = sorted(rows.values(), key=lambda r: (RANK.index(r["cls"]), list(PROGRAMS.values()).index(r["program"]),
                                             METRICS.index(r["metric"])))
    clauses = {g.guide_id: {**g.precedence_clause, "date_stated": g.effective_date is not None}
               for g in guides if g.precedence_clause and g.guide_id in compared}
    with_tables = [g for g in guides if (settings.requirements_dir / f"{g.guide_id}.yaml").exists()]
    return {"rows": out, "clauses": clauses, "guides_read": len(with_tables), "guides_compared": len(compared),
            "counts": {c: sum(r["cls"] == c for r in out) for c in RANK}}


@lru_cache(maxsize=2)
def _built(_stamp: tuple) -> dict:
    return build()


def register() -> dict:
    """The register, built again only when a guide, a table, the rules or the list of uses changes."""
    files = [settings.guides_registry, settings.rules_file, _uses_file(), *settings.requirements_dir.glob("*.yaml")]
    return _built(tuple(sorted((str(f), f.stat().st_mtime_ns) for f in files)))
