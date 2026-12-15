"""OFFLINE=true: no request leaves the machine. Cloud LLMs are refused (templates instead),
Ollama only on this machine, the embedder reads the local cache only, /api/health tells the frontend."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.llm import provider as prov
from app.main import app
from tests.test_explain import OUTSIDE_WADI, run
from tests.test_explain import provider  # noqa: F401  fixture

client = TestClient(app)


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(settings, "offline", True)
    monkeypatch.setattr(settings, "gemini_api_key", "test-not-a-real-key")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)


@pytest.mark.parametrize("name", ["claude", "gemini", "google", "anthropic"])
def test_cloud_providers_are_refused(offline, name):
    p = prov.get_provider(name)
    assert isinstance(p, prov.OfflineBlocked) and not p.is_available()
    with pytest.raises(prov.LLMUnavailable):
        p.generate_structured("s", "p", object)


def test_ollama_only_on_this_machine(offline, monkeypatch):
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:11434")
    assert isinstance(prov.get_provider("ollama"), prov.OllamaProvider)
    monkeypatch.setattr(settings, "ollama_base_url", "http://gpu-box.example.com:11434")
    assert isinstance(prov.get_provider("ollama"), prov.OfflineBlocked)


def test_online_mode_is_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "offline", False)
    monkeypatch.setattr(settings, "gemini_api_key", "test-not-a-real-key")
    assert isinstance(prov.get_provider("gemini"), prov.GeminiProvider)


def test_health_reports_offline(offline, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    b = client.get("/api/health").json()
    assert b["offline"] is True and b["llm_available"] is False


def test_check_explains_with_templates_when_offline(offline, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    b = run(OUTSIDE_WADI, street_width_m=20)
    assert {r["explanation"]["source"] for r in b["results"]} == {"template"}


def test_embedder_reads_the_local_cache_only(offline, monkeypatch):
    calls = []

    def fake_download(repo, filename, **kw):
        calls.append(kw)
        raise FileNotFoundError("stop here")
    import huggingface_hub
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", fake_download)
    from app.retrieval.embedder import OnnxEmbedder
    with pytest.raises(FileNotFoundError):
        OnnxEmbedder("m", "onnx/model.onnx", "tok.model")
    assert calls and calls[0].get("local_files_only") is True
