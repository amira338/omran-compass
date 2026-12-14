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
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    # LLM layer (app/llm): "claude" or "ollama"
    llm_provider: str = "claude"
    anthropic_api_key: str | None = None
    claude_model: str = "claude-opus-5-5"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"


settings = Settings()
