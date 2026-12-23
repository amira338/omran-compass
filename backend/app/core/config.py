from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    crs_metric: str = "EPSG:32638"
    chroma_dir: Path = ROOT / "data/index/chroma"
    guides_registry: Path = ROOT / "data/guides/registry.json"
    requirements_dir: Path = ROOT / "data/guides/requirements"
    gis_dir: Path = ROOT / "data/gis"
    rules_file: Path = Path(__file__).resolve().parents[1] / "rules/rules.yaml"
    # Retrieval (app/rag). Default: a small multilingual model as int8 ONNX on the CPU (~120 MB of RAM).
    # On a stronger machine set EMBEDDING_MODEL=BAAI/bge-m3 with its ONNX file, empty prefixes and cls pooling.
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_onnx_file: str = "onnx/model_qint8_avx512_vnni.onnx"
    embedding_tokenizer_file: str = "onnx/sentencepiece.bpe.model"  # or a tokenizer.json
    embedding_query_prefix: str = "query: "
    embedding_passage_prefix: str = "passage: "
    embedding_pooling: str = "mean"  # "mean" (e5) or "cls" (bge)
    embedding_batch_size: int = 16
    embedding_max_tokens: int = 512
    reranker_enabled: bool = False  # cross-encoder reranking is not wired in this build
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    guides_raw_dir: Path = ROOT / "data/guides/raw"
    guides_text_dir: Path = ROOT / "data/guides/text"

    # LLM layer (app/llm): "claude", "gemini" or "ollama". Keys go in the repo-root .env (ROOT / ".env").
    llm_provider: str = "claude"
    anthropic_api_key: str | None = None
    claude_model: str = "claude-opus-5-5"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"  # stable Flash with a free tier (Google AI Studio, Dec 2026)
    # tried once when gemini_model is overloaded or out of quota (Google 429/5xx); empty = no fallback
    gemini_fallback_model: str | None = "gemini-3.1-flash-lite"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"

    # Air-gapped mode (docs/offline.md): no request leaves the machine. The embedding model is read from
    # the local Hugging Face cache only, cloud LLM providers are refused (Ollama on this machine or templates),
    # and the frontend shows no external basemap.
    offline: bool = False

    # Privacy (app/core/privacy.py): query strings are redacted from the access log unless this is true.
    log_queries: bool = False


settings = Settings()

if settings.offline:
    # read by huggingface_hub at import: no download and no update check
    import os
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
