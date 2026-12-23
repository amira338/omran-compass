"""LangGraph pipeline:
locate_parcel -> select_guides -> extract_requirements -> compare -> report
"""
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.core.schemas import Guide, ProjectType
from app.gis.spatial_join import approximate_zones, district_for_parcel, parcel_attributes, parcel_geometry, zones_for_parcel
from app.gis.areas import declared_area
from app.ingest.requirements_store import requirements_for, rule_inputs
from app.ingest.versioning import active_guides, load_registry
from app.report.builder import build_report
from app.rules.engine import classify


class State(TypedDict, total=False):
    request: dict
    zones: list[str]
    inputs: dict
    guides: list[dict]
    requirements: list
    findings: list
    report: dict
    audit: list[str]
    parcel_info: dict
    newer_versions: list


def locate_parcel(s: State) -> State:
    r = s["request"]
    parcel = parcel_geometry(r.get("parcel_id"), r.get("lon"), r.get("lat"),
                             r.get("parcel_geometry"), r.get("front_side"))
    zones = zones_for_parcel(parcel)
    attrs = parcel_attributes(parcel)
    district = district_for_parcel(parcel)
    inputs = rule_inputs(ProjectType(r["project_type"]), parcel_area_m2=round(attrs["area_m2"], 1), **{
        **{k: r.get(k) for k in ("unit_area_m2", "has_courtyard", "floors", "building_type", "activity",
                                 "units_count", "total_floor_area_m2", "activity_area_m2")},
        "street_width_m": r.get("street_width_m") or attrs.get("street_width_m")})
    declared = declared_area(r.get("area_code"))
    given = {k: v for k, v in inputs.items() if v is not None}
    source = "مرسومة من المستخدم" if r.get("parcel_geometry") else "قطعة تجريبية"
    where = f"حي {district['name']} (OpenStreetMap)" if district else "حي غير محدد في OpenStreetMap"
    return {"zones": zones + ([declared["zone_id"]] if declared else []), "inputs": inputs,
            "parcel_info": {"source": source, "district": district, "area_m2": round(attrs["area_m2"], 1),
                            "approximate_zones": approximate_zones(zones)},
            "audit": s.get("audit", []) + [f"القطعة: {source}، مساحتها {attrs['area_m2']:,.0f} م²، {where}",
                                            f"تقاطع مكاني (EPSG:32638): القطعة تقع في {zones}",
                                            f"مدخلات المشروع: {given}"]
                     + ([declared["note"]] if declared else [])}


def select_guides(s: State) -> State:
    pt = ProjectType(s["request"]["project_type"])
    guides = active_guides(s["zones"], pt, activity=s["inputs"].get("activity"))
    audit = [f"الأدلة السارية: {[f'{g.name} ({g.version})' for g in guides]}"]
    active_ids = {g.guide_id for g in guides}
    newer = []
    for g in load_registry():
        if g.supersedes and g.guide_id in active_ids:
            audit.append(f"استُبعدت النسخة {g.supersedes} لأن {g.guide_id} ألغتها.")
        # an official newer version exists but is not extracted yet: say so, keep using the verified one
        if g.supersedes in active_ids and g.status.value != "verified":
            old = next(x for x in guides if x.guide_id == g.supersedes)
            msg = (f"يوجد إصدار أحدث من «{old.short_name or old.name}» هو {g.version} ({g.guide_id})، "
                   f"مجموع من مصدره الرسمي ولم تُستخرج اشتراطاته بعد. النتائج مبنية على الإصدار {old.version}.")
            newer.append({"guide_id": old.guide_id, "newer_id": g.guide_id, "newer_version": g.version, "message": msg})
            audit.append(msg)
    return {"guides": [g.model_dump(mode="json") for g in guides], "newer_versions": newer,
            "audit": s["audit"] + audit}


def extract_requirements(s: State) -> State:
    pt = ProjectType(s["request"]["project_type"])
    reqs, audit = [], []
    for gd in s["guides"]:
        r, a = requirements_for(Guide(**gd), pt, s["inputs"])
        reqs += r
        audit += a
    return {"requirements": reqs, "audit": s["audit"] + audit + [f"عدد الاشتراطات المستخرجة: {len(reqs)}"]}


def compare(s: State) -> State:
    findings = classify(s["requirements"])
    return {"findings": findings,
            "audit": s["audit"] + [f"{f.label}: {f.verdict.value} - {f.reason}" for f in findings]}


def report(s: State) -> State:
    r = s["request"]
    pid = "drawn" if r.get("parcel_geometry") else (r.get("parcel_id") or "point")
    rep = build_report(pid, s["findings"], s["audit"], s["guides"])
    rep["parcel"] = s.get("parcel_info")
    rep["newer_versions"] = s.get("newer_versions", [])
    return {"report": rep}


def build_graph():
    g = StateGraph(State)
    for name, fn in [("locate_parcel", locate_parcel), ("select_guides", select_guides),
                     ("extract_requirements", extract_requirements), ("compare", compare), ("report", report)]:
        g.add_node(name, fn)
    g.set_entry_point("locate_parcel")
    g.add_edge("locate_parcel", "select_guides")
    g.add_edge("select_guides", "extract_requirements")
    g.add_edge("extract_requirements", "compare")
    g.add_edge("compare", "report")
    g.add_edge("report", END)
    return g.compile()
