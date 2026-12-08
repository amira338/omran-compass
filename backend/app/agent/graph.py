"""LangGraph pipeline:
locate_parcel -> select_guides -> retrieve -> extract_requirements -> compare -> report
"""
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.gis.spatial_join import parcel_geometry, zones_for_parcel
from app.ingest.versioning import active_guides
from app.report.builder import build_report
from app.rules.engine import classify


class State(TypedDict, total=False):
    request: dict
    zones: list[str]
    guides: list[dict]
    requirements: list
    findings: list
    report: dict
    audit: list[str]


def locate_parcel(s: State) -> State:
    r = s["request"]
    parcel = parcel_geometry(r.get("parcel_id"), r.get("lon"), r.get("lat"))
    zones = zones_for_parcel(parcel)
    return {"zones": zones, "audit": s.get("audit", []) + [f"تقاطع مكاني (EPSG:32638): المناطق {zones}"]}


def select_guides(s: State) -> State:
    guides = active_guides(s["zones"], s["request"]["project_type"])
    names = [f"{g.name} ({g.version})" for g in guides]
    return {"guides": [g.model_dump(mode="json") for g in guides],
            "audit": s["audit"] + [f"الأدلة السارية: {names}"]}


def extract_requirements(s: State) -> State:
    # TODO: retrieval + LLM structured extraction. Returns [] until guides are indexed.
    return {"requirements": [], "audit": s["audit"] + ["استخراج الاشتراطات: لم يُنفذ بعد"]}


def compare(s: State) -> State:
    return {"findings": classify(s["requirements"])}


def report(s: State) -> State:
    pid = s["request"].get("parcel_id") or "point"
    return {"report": build_report(pid, s["findings"], s["audit"])}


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
