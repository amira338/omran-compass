from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.check_route import router as check_router
from app.api.envelope_route import router as envelope_router
from app.api.retrieval_route import router as retrieval_router
from app.api.routes import router
from app.core import privacy
from app.core.config import settings
from app.llm import get_provider

privacy.install(settings.log_queries)  # no search text in the server log

app = FastAPI(title="بوصلة العمران API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api")
app.include_router(envelope_router, prefix="/api")
app.include_router(check_router, prefix="/api")
app.include_router(retrieval_router, prefix="/api")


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
    return {"status": "ok", "llm_provider": name, "llm_available": bool(available)}
