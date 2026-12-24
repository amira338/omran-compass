"""Verified requirement tables per guide (data/guides/requirements/<guide_id>.yaml).

Each record is read from the guide itself with its article and page. Records may depend on
project inputs: `value_expr` (e.g. "max(street_width_m / 5, 3)") and `when` (e.g. "unit_area_m2 <= 130").
Expressions are evaluated with a whitelist of AST nodes, no builtins.
"""
import ast
import math
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import settings
from app.core.schemas import Citation, Guide, ProjectType, Requirement
from app.ingest.activities import kind_of

_ALLOWED = (ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Call, ast.Name, ast.Load,
            ast.Constant, ast.And, ast.Or, ast.Not, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub,
            ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.In, ast.NotIn, ast.Tuple, ast.IfExp)
_FUNCS = {"max": max, "min": min, "ceil": math.ceil}


class MissingInput(Exception):
    def __init__(self, names: set[str]):
        self.names = names


def evaluate(expr: str, inputs: dict):
    """The expression's value. MissingInput when it needs an input nobody gave, except where the known part of an
    and/or already settles it («villa and street < 30» is false for a flat building, whatever the street)."""
    return _evaluate(ast.parse(expr, mode="eval"), expr, inputs)


def _evaluate(tree: ast.Expression, expr: str, inputs: dict):
    if isinstance(tree.body, ast.BoolOp):
        settles = isinstance(tree.body.op, ast.Or)
        missing = set()
        for part in tree.body.values:
            try:
                if bool(_evaluate(ast.Expression(part), expr, inputs)) is settles:
                    return settles
            except MissingInput as e:
                missing |= e.names
        if missing:
            raise MissingInput(missing)
        return not settles
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"disallowed expression: {expr}")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in _FUNCS):
            raise ValueError(f"disallowed call: {expr}")
        if isinstance(node, ast.Name) and node.id not in _FUNCS:
            names.add(node.id)
    missing = {n for n in names if inputs.get(n) is None}
    if missing:
        raise MissingInput(missing)
    return eval(compile(tree, "<rule>", "eval"), {"__builtins__": {}}, {**_FUNCS, **inputs})


INPUT_LABELS = {"street_width_m": "عرض الشارع", "unit_area_m2": "مساحة الوحدة السكنية", "has_courtyard": "وجود فناء داخلي",
                "floors": "عدد أدوار المبنى", "building_type": "نوع المبنى (فيلا أو عمارة)", "activity": "نوع النشاط", "activity_kind": "نوع النشاط",
                "parcel_area_m2": "مساحة الأرض", "total_floor_area_m2": "إجمالي مسطحات البناء",
                "units_count": "عدد الوحدات", "activity_area_m2": "مساحة النشاط"}


def rule_inputs(project_type: ProjectType, *, parcel_area_m2: float | None = None, **given) -> dict:
    """Every input the tables' conditions may read, from what the user gave. One value is derived: the building
    type of a residential project, only where the ministry guide's own definitions settle it (3-1: a villa has at
    most two floors; 3-2: a block of flats has more than two floors and at least three units). Otherwise it stays
    unknown and the requirements that depend on it say so."""
    out = {k: given.get(k) for k in INPUT_LABELS}
    out["parcel_area_m2"] = parcel_area_m2
    floors, units = out["floors"], out["units_count"]
    if project_type == ProjectType.mixed:
        out["building_type"] = "apartment"  # 3-3, 3-4: flats over shops or offices are blocks of flats
    elif project_type == ProjectType.commercial:
        out["building_type"] = None
    elif out["building_type"] is None and floors and units:
        if floors > 2 and units >= 3:
            out["building_type"] = "apartment"
        elif floors <= 2 and units == 1:
            out["building_type"] = "villa"
    if project_type == ProjectType.residential:
        out["activity"] = None
    out["activity_kind"] = kind_of(out["activity"])
    return out


@lru_cache(maxsize=256)
def _table(path: Path, _mtime: int) -> dict:
    """The parsed table, read again only when the file changes. Callers never modify it."""
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def requirements_for(guide: Guide, project_type: ProjectType, inputs: dict) -> tuple[list[Requirement], list[str]]:
    """Return the guide's requirements that apply, plus audit notes."""
    path = settings.requirements_dir / f"{guide.guide_id}.yaml"
    if not path.exists():
        return [], [f"{guide.name} ({guide.version}): لا يوجد جدول اشتراطات موثق بعد."]
    data = _table(path, path.stat().st_mtime_ns)
    out, audit = [], []
    if guide.effective_date is None:
        audit.append(f"{guide.name} ({guide.version}): تاريخ السريان غير مذكور في الدليل نفسه؛ استُخدم لأنه أحدث نسخة منشورة.")
    if data.get("refers"):  # what the guide leaves to the building rules of the area, in its own words
        c = data["refers"]["citation"]
        audit.append(f"{guide.short_name or guide.name}: {data['refers']['text']} ({c['article']}، ص{c.get('printed_page', c['page'])})")
    for rec in data.get("requirements", []):
        if project_type.value not in rec.get("applies_to", [pt.value for pt in ProjectType]):
            continue
        cit = Citation(guide_id=guide.guide_id, guide_name=guide.name, short_name=guide.short_name, **rec["citation"])
        cond = " و ".join(c for c in (rec.get("when"), rec.get("value_expr")) if c) or None
        base = dict(metric=rec["metric"], operator=rec.get("operator"), scope=guide.scope,
                    issuing_authority=guide.issuing_authority, note=rec.get("note"), exception=rec.get("exception"), citation=cit,
                    overrides_area=rec.get("overrides_area", False),
                    version=guide.version, applies_to=rec.get("applies_to"), condition=cond)
        try:
            if rec.get("when") and not evaluate(rec["when"], inputs):
                continue
            value = evaluate(rec["value_expr"], inputs) if "value_expr" in rec else rec["value"]
            out.append(Requirement(value=value, **base))
        except MissingInput as e:
            need = "، ".join(INPUT_LABELS.get(n, n) for n in sorted(e.names))
            # keep one unresolved record per metric so the gap shows in the report
            if not any(r.metric == rec["metric"] and r.value is None and r.citation.guide_id == guide.guide_id
                       for r in out):
                out.append(Requirement(value=None, ambiguous=True,
                                       **{**base, "note": f"يعتمد على مدخل غير متوفر: {need}"}))
            audit.append(f"{guide.name} - {rec['metric']}: يحتاج إدخال {need}.")
    return out, audit
