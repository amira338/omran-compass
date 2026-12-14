"""Verified requirement tables per guide (data/guides/requirements/<guide_id>.yaml).

Each record is read from the guide itself with its article and page. Records may depend on
project inputs: `value_expr` (e.g. "max(street_width_m / 5, 3)") and `when` (e.g. "unit_area_m2 <= 130").
Expressions are evaluated with a whitelist of AST nodes, no builtins.
"""
import ast

import yaml

from app.core.config import settings
from app.core.schemas import Citation, Guide, ProjectType, Requirement

_ALLOWED = (ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Call, ast.Name, ast.Load,
            ast.Constant, ast.And, ast.Or, ast.Not, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.USub,
            ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.IfExp)
_FUNCS = {"max": max, "min": min}


class MissingInput(Exception):
    def __init__(self, names: set[str]):
        self.names = names


def evaluate(expr: str, inputs: dict):
    tree = ast.parse(expr, mode="eval")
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
                "floors": "عدد أدوار المبنى"}


def requirements_for(guide: Guide, project_type: ProjectType, inputs: dict) -> tuple[list[Requirement], list[str]]:
    """Return the guide's requirements that apply, plus audit notes."""
    path = settings.requirements_dir / f"{guide.guide_id}.yaml"
    if not path.exists():
        return [], [f"{guide.name} ({guide.version}): لا يوجد جدول اشتراطات موثق بعد."]
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    out, audit = [], []
    for rec in data.get("requirements", []):
        if project_type.value not in rec.get("applies_to", [pt.value for pt in ProjectType]):
            continue
        cit = Citation(guide_id=guide.guide_id, guide_name=guide.name, short_name=guide.short_name, **rec["citation"])
        cond = " و ".join(c for c in (rec.get("when"), rec.get("value_expr")) if c) or None
        base = dict(metric=rec["metric"], operator=rec.get("operator"), scope=guide.scope,
                    issuing_authority=guide.issuing_authority, note=rec.get("note"), citation=cit,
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
