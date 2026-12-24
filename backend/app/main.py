from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.ask import router as ask_router
from app.api.check_route import router as check_router
from app.api.conflicts_route import router as conflicts_router
from app.api.envelope_route import router as envelope_router
from app.api.guide_route import router as guide_router
from app.api.options_route import router as options_router
from app.api.rag_route import router as rag_router
from app.api.routes import router
from app.core import privacy
from app.core.config import settings
from app.llm import get_provider
from app.llm.usage import explanation_cache, meter

privacy.install(settings.log_queries)  # no search text in the server log

# when this process loaded the code: an old time in /api/health means the server runs stale code
STARTED_AT = datetime.now().isoformat(timespec="seconds")
print(f"Omran API: code loaded at {STARTED_AT}", flush=True)

app = FastAPI(title="بوصلة العمران API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api")
app.include_router(envelope_router, prefix="/api")
app.include_router(check_router, prefix="/api")
app.include_router(rag_router, prefix="/api")
app.include_router(guide_router, prefix="/api")
app.include_router(options_router, prefix="/api")
app.include_router(ask_router, prefix="/api")
app.include_router(conflicts_router, prefix="/api")


@app.get("/health")
@app.get("/api/health")
def health():
    """Liveness plus which LLM is configured. No call to Anthropic: Claude counts as available
    when credentials are present; Ollama gets a 1-second ping."""
    try:
        p = get_provider()
        name, available = p.name, p.is_available(timeout=1) if p.name == "ollama" else p.is_available()
    except ValueError:
        name, available = settings.llm_provider, False
    return {"status": "ok", "llm_provider": name, "llm_available": bool(available), "offline": settings.offline,
            "started_at": STARTED_AT}


@app.get("/api/usage")
def usage(last: int = 50):
    """LLM usage since the server started (AI FinOps): calls, tokens, latency, cache hits.
    In memory only; counts and timings, never prompts or answers."""
    return {**meter.summary(last=max(0, min(last, 500))), "explanation_cache_entries": len(explanation_cache)}
