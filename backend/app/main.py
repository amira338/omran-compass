from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.envelope_route import router as envelope_router
from app.api.routes import router

app = FastAPI(title="بوصلة العمران API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api")
app.include_router(envelope_router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok"}
