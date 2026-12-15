"""LangGraph pipeline for checking a user's project, with explanations:

    locate_parcel -> applicable_requirements -> compliance_check -> source_quotes -> explain -> assemble

Every node is small and pure on the state. The verdicts come only from compliance_check (rule-based,
rules/compliance.py); the later nodes add text around them and `assemble` refuses to return a result
whose status changed after compliance_check. Nothing is stored.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.core.config import settings
from app.ingest.requirements_store import requirements_for
from app.ingest.versioning import active_guides, newer_unverified
from app.rules.compliance import DISCLAIMER, check, not_covered, summary

NODES = ["locate_parcel", "applicable_requirements", "compliance_check", "source_quotes", "explain", "assemble"]


class CheckState(TypedDict, total=False):
    request: dict  # {"parcel_geometry", "project": ProjectInput, "conditions": SiteConditions, "use_llm": bool}
    parcel_info: dict
    guides: list
    requirements: list
    notes: list[str]
    results: list[dict]
    statuses: dict[str, str]  # snapshot taken by compliance_check
    quotes: dict[str, dict | None]
    explanations: dict[str, dict]
    trail: list[dict]  # which nodes ran, and what each did
    response: dict


QUOTE_CHARS = 500


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _step(s: CheckState, node: str, detail: str) -> list[dict]:
    return s.get("trail", []) + [{"node": node, "detail": detail, "at": _now()}]


def data_versions() -> list[dict]:
    """Fingerprints of the rule data the verdicts came from, so a report says exactly which tables it used."""
    files = sorted(settings.requirements_dir.glob("*.yaml")) + [settings.rules_file]
    return [{"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()[:12]} for f in files]


def _short_quote(q: dict | None) -> dict | None:
    if not q:
        return None
    text = q["text"] if len(q["text"]) <= QUOTE_CHARS else q["text"][:QUOTE_CHARS].rsplit(" ", 1)[0] + " …"
    return {"text": text, "guide_id": q["guide_id"], "page": q["page"], "clause": q.get("clause"),
            "text_quality": q.get("text_quality", "ok")}


def locate_parcel(s: CheckState) -> CheckState:
    from app.gis.spatial_join import parcel_info
    info = parcel_info(s["request"]["parcel_geometry"])  # ValueError with an Arabic message
    zones = "، ".join(z["zone_id"] for z in info["zones"]) or "لا نطاق خاص"
    return {"parcel_info": info, "trail": _step(s, "locate_parcel", f"مساحة القطعة {info['area_m2']:,.0f} م²؛ النطاقات: {zones}")}


def applicable_requirements(s: CheckState) -> CheckState:
    from app.api.check_route import inputs_for
    r = s["request"]
    project = r["project"]
    guides = active_guides([z["zone_id"] for z in s["parcel_info"]["zones"]], project.land_use)
    inputs = inputs_for(project, r["conditions"])
    reqs, notes = [], []
    for g in guides:
        got, a = requirements_for(g, project.land_use, inputs)
        reqs += got
        notes += a
    notes = list(dict.fromkeys(notes + [n["message"] for n in newer_unverified(guides)]))
    return {"guides": guides, "requirements": reqs, "notes": notes,
            "trail": _step(s, "applicable_requirements", f"{len(guides)} دليل ساري، {len(reqs)} اشتراط")}


def compliance_check(s: CheckState) -> CheckState:
    results = [asdict(x) for x in check(s["request"]["project"], s["parcel_info"], s["requirements"], s["guides"])]
    return {"results": results, "statuses": {r["metric"]: r["status"] for r in results},
            "trail": _step(s, "compliance_check", "فحص بالقواعد الثابتة: " + "، ".join(
                f"{r['label']} {r['status_ar']}" for r in results))}


def source_quotes(s: CheckState) -> CheckState:
    """The clause text behind each result's binding source: page lookup in the index, no model loaded."""
    from app.retrieval.hybrid import quote
    from app.retrieval.store import IndexNotBuilt, get_index
    try:
        idx = get_index()
    except IndexNotBuilt:
        return {"quotes": {}, "trail": _step(s, "source_quotes", "فهرس نصوص الأدلة غير مبني؛ بدون اقتباسات")}
    quotes, found = {}, 0
    for r in s["results"]:
        src = next((x for x in r["sources"] if x["value"] == r["limit"]), r["sources"][0] if r["sources"] else None)
        q = quote(src["guide_id"], src["page"], " ".join(filter(None, [src.get("note"), r["label"], src["article"]])),
                  index=idx, fallback=False) if src else None
        quotes[r["metric"]] = q
        found += q is not None
    return {"quotes": quotes, "trail": _step(s, "source_quotes", f"نص المادة لـ{found} من {len(s['results'])} بند")}


def explain_node(s: CheckState) -> CheckState:
    from app.report.explain import explain
    provider = None
    if s["request"].get("use_llm", True):
        from app.llm import get_provider
        try:
            p = get_provider()
            provider = p if p.is_available() else None
        except Exception:
            provider = None
    exps, audit = explain(s["results"], s.get("quotes", {}), provider)
    return {"explanations": exps, "trail": _step(s, "explain", " ".join(audit))}


def assemble(s: CheckState) -> CheckState:
    changed = [r["metric"] for r in s["results"] if r["status"] != s["statuses"][r["metric"]]]
    if changed:  # a node after compliance_check altered a verdict: never return that
        raise RuntimeError(f"verdict changed after compliance_check: {changed}")
    quotes = s.get("quotes", {})
    results = [{**r, "explanation": s["explanations"].get(r["metric"]), "quote": _short_quote(quotes.get(r["metric"]))}
               for r in s["results"]]
    g = s["guides"]
    trail = _step(s, "assemble", "تجميع التقرير")
    return {"trail": trail, "response": {
        "parcel_info": s["parcel_info"],
        "guides": [{"guide_id": x.guide_id, "name": x.short_name or x.name, "version": x.version,
                    "issuing_authority": x.issuing_authority, "url": x.source_url} for x in g],
        "results": results,
        "summary": summary_of(s["results"]),
        "not_covered": not_covered_of(s["results"]),
        "notes": s["notes"],
        "trail": trail,
        "generated_at": _now(),
        "data_versions": data_versions(),
        "disclaimer": DISCLAIMER,
    }}


def _as_results(rows: list[dict]):
    from app.rules.compliance import CheckResult
    return [CheckResult(**r) for r in rows]


def summary_of(rows: list[dict]) -> dict:
    return summary(_as_results(rows))


def not_covered_of(rows: list[dict]) -> list[dict]:
    return not_covered(_as_results(rows))


def build_check_graph():
    g = StateGraph(CheckState)
    fns = [locate_parcel, applicable_requirements, compliance_check, source_quotes, explain_node, assemble]
    for name, fn in zip(NODES, fns):
        g.add_node(name, fn)
    g.set_entry_point(NODES[0])
    for a, b in zip(NODES, NODES[1:]):
        g.add_edge(a, b)
    g.add_edge(NODES[-1], END)
    return g.compile()


_graph = None


def run_check_graph(parcel_geometry: dict, project, conditions, use_llm: bool = True) -> dict:
    global _graph
    if _graph is None:
        _graph = build_check_graph()
    out = _graph.invoke({"request": {"parcel_geometry": parcel_geometry, "project": project,
                                     "conditions": conditions, "use_llm": use_llm}, "trail": []})
    return out["response"]
