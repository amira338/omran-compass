from fastapi import APIRouter, HTTPException

from app.agent.graph import build_graph
from app.core.schemas import AnalyzeRequest, Guide
from app.ingest.versioning import load_registry, save_registry

router = APIRouter()
_graph = build_graph()


@router.post("/analyze")
def analyze(req: AnalyzeRequest):
    try:
        out = _graph.invoke({"request": req.model_dump(), "audit": []})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return out["report"]


@router.get("/guides", response_model=list[Guide])
def list_guides():
    return load_registry()


@router.post("/guides", response_model=Guide)
def add_guide(guide: Guide):
    guides = load_registry()
    if any(g.guide_id == guide.guide_id for g in guides):
        raise HTTPException(409, "guide_id exists")
    save_registry(guides + [guide])
    # TODO: trigger PDF parsing + reindex for this guide
    return guide
