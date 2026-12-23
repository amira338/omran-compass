"""One switchable LLM layer. Pick the provider with LLM_PROVIDER in .env ("claude", "gemini" or "ollama").

The LLM only reads text and writes explanations or extraction candidates. It never decides
compliance: rules/engine.py does that deterministically. When no provider is available
(no key, Ollama not running) callers keep their deterministic results and skip the LLM part.

To add another provider later: write one more class with `name`, `is_available`, `generate`
and `generate_structured`, then add it to PROVIDERS.
"""
from __future__ import annotations

import base64
import json
import os
import time
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

T = TypeVar("T", bound=BaseModel)


def _usage(obj, inp: str, out: str) -> dict | None:
    """Token counts from an SDK usage object (None when the SDK gives none). Counts only, no content."""
    if obj is None:
        return None
    i, o = getattr(obj, inp, None), getattr(obj, out, None)
    return {"input_tokens": i if isinstance(i, int) else None, "output_tokens": o if isinstance(o, int) else None}


class LLMUnavailable(RuntimeError):
    """The selected provider cannot be reached or has no credentials."""


class LLMProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def generate(self, system: str, prompt: str, *, max_tokens: int = 1024,
                 temperature: float = 0.0) -> str: ...

    def generate_structured(self, system: str, prompt: str, schema: type[T], *,
                            images: list[bytes] | None = None, max_tokens: int = 1024) -> T | None:
        """Answer as an instance of `schema` (None if the model refused or the output did not fit)."""
        ...


class ClaudeProvider:
    name = "claude"
    last_usage: dict | None = None  # token counts of the last call (app/llm/usage.py)

    def __init__(self, model: str | None = None, client=None):
        self.model = model or settings.claude_model
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic
            # an explicit key from .env wins; otherwise the SDK resolves env vars or `ant auth login`
            self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None)
        return self._client

    def is_available(self) -> bool:
        try:
            c = self.client
        except Exception:
            return False
        return bool(getattr(c, "api_key", None) or getattr(c, "auth_token", None)
                    or getattr(c, "credentials", None))

    def generate(self, system, prompt, *, max_tokens=1024, temperature=0.0):
        r = self.client.messages.create(model=self.model, max_tokens=max_tokens, temperature=temperature,
                                        system=system, messages=[{"role": "user", "content": prompt}])
        self.last_usage = _usage(getattr(r, "usage", None), "input_tokens", "output_tokens")
        return "".join(b.text for b in r.content if getattr(b, "type", None) == "text")

    def generate_structured(self, system, prompt, schema, *, images=None, max_tokens=1024):
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                "data": base64.standard_b64encode(img).decode()}}
                   for img in images or []]
        content.append({"type": "text", "text": prompt})
        r = self.client.messages.parse(model=self.model, max_tokens=max_tokens, system=system,
                                       messages=[{"role": "user", "content": content}], output_format=schema)
        self.last_usage = _usage(getattr(r, "usage", None), "input_tokens", "output_tokens")
        if r.stop_reason == "refusal" or r.parsed_output is None:
            return None
        return r.parsed_output


class OllamaProvider:
    """Local models through Ollama's /api/chat. Plain httpx, no extra dependency."""
    name = "ollama"
    last_usage: dict | None = None

    def __init__(self, base_url: str | None = None, model: str | None = None, client: httpx.Client | None = None):
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.http = client or httpx.Client(timeout=120)

    def is_available(self, timeout: float = 3) -> bool:
        try:
            return self.http.get(f"{self.base_url}/api/tags", timeout=timeout).status_code == 200
        except httpx.HTTPError:
            return False

    def _chat(self, system, prompt, *, max_tokens, temperature, images=None, fmt=None) -> str:
        user = {"role": "user", "content": prompt}
        if images:  # needs a vision model in OLLAMA_MODEL (e.g. qwen2.5vl)
            user["images"] = [base64.standard_b64encode(i).decode() for i in images]
        body = {"model": self.model, "stream": False,
                "messages": [{"role": "system", "content": system}, user],
                "options": {"temperature": temperature, "num_predict": max_tokens}}
        if fmt is not None:
            body["format"] = fmt
        try:
            r = self.http.post(f"{self.base_url}/api/chat", json=body)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise LLMUnavailable(f"Ollama at {self.base_url} did not answer: {e}") from e
        data = r.json()
        self.last_usage = {"input_tokens": data.get("prompt_eval_count"), "output_tokens": data.get("eval_count")}
        return data["message"]["content"]

    def generate(self, system, prompt, *, max_tokens=1024, temperature=0.0):
        return self._chat(system, prompt, max_tokens=max_tokens, temperature=temperature)

    def generate_structured(self, system, prompt, schema, *, images=None, max_tokens=1024):
        text = self._chat(system, prompt, max_tokens=max_tokens, temperature=0.0,
                          images=images, fmt=schema.model_json_schema())
        try:
            return schema.model_validate(json.loads(text))
        except (json.JSONDecodeError, ValidationError):
            return None


class GeminiProvider:
    """Google Gemini through the official google-genai SDK. Key: GEMINI_API_KEY (Google AI Studio).
    Free tier: Google may use the inputs to improve its products, so callers send only public guide text
    and rule results, never parcel geometry or anything that identifies the user."""
    name = "gemini"
    last_usage: dict | None = None

    # Google answers these when a model is overloaded or the free quota of that model is used up
    RETRY_ON = {429, 500, 503, 504}

    def __init__(self, model: str | None = None, api_key: str | None = None, client=None, timeout_s: float = 20,
                 fallback_model: str | None = ...):
        self.model = model or settings.gemini_model
        self.fallback_model = settings.gemini_fallback_model if fallback_model is ... else fallback_model
        self.last_model: str | None = None  # the model that answered the last call (the fallback, if it was used)
        self._key = api_key if api_key is not None else settings.gemini_api_key
        self._client = client
        self.timeout_ms = int(timeout_s * 1000)

    @property
    def client(self):
        if self._client is None:
            if not self._key:
                raise LLMUnavailable("GEMINI_API_KEY is not set")
            from google import genai
            from google.genai import types
            self._client = genai.Client(api_key=self._key, http_options=types.HttpOptions(timeout=self.timeout_ms))
        return self._client

    def is_available(self) -> bool:
        return bool(self._client is not None or self._key)

    def _config(self, system, max_tokens, **extra):
        from google.genai import types
        # Gemini 3.6+ ignores temperature (and warns), so it is not sent
        return types.GenerateContentConfig(system_instruction=system, max_output_tokens=max_tokens, **extra)

    # model -> time.monotonic() until which it is skipped: after a busy answer the next calls go straight to
    # the fallback for a while instead of waiting ~20 s for the same 503/504 again (shared by all instances)
    BUSY_FOR_S = 600
    _busy_until: dict[str, float] = {}

    def _models(self) -> list[str]:
        models = [self.model] + ([self.fallback_model] if self.fallback_model and self.fallback_model != self.model else [])
        if len(models) > 1 and self._busy_until.get(self.model, 0) > time.monotonic():
            models.reverse()  # still tried after the fallback, if that one is busy too
        return models

    def _generate(self, contents, config):
        """generate_content on the configured model; once on the fallback model when Google says the first
        is overloaded or out of quota (and for the next BUSY_FOR_S seconds the fallback is tried first).
        Any other failure (bad key, bad request) is not retried."""
        models = self._models()
        for i, model in enumerate(models):
            try:
                r = self.client.models.generate_content(model=model, contents=contents, config=config)
                self.last_model = model
                if model == self.model:
                    self._busy_until.pop(model, None)
                return r
            except LLMUnavailable:
                raise
            except Exception as e:
                busy = getattr(e, "code", None) in self.RETRY_ON
                if busy:
                    self._busy_until[model] = time.monotonic() + self.BUSY_FOR_S
                if i + 1 < len(models) and busy:
                    continue
                raise LLMUnavailable(f"Gemini did not answer: {type(e).__name__} {getattr(e, 'code', '') or ''}".strip()) from e

    def generate(self, system, prompt, *, max_tokens=1024, temperature=0.0):
        r = self._generate(prompt, self._config(system, max_tokens))
        self.last_usage = _usage(getattr(r, "usage_metadata", None), "prompt_token_count", "candidates_token_count")
        return r.text or ""

    def generate_structured(self, system, prompt, schema, *, images=None, max_tokens=1024):
        from google.genai import types
        contents = [types.Part.from_bytes(data=img, mime_type="image/png") for img in images or []] + [prompt]
        r = self._generate(contents, self._config(system, max_tokens, response_mime_type="application/json",
                                                  response_schema=schema))
        self.last_usage = _usage(getattr(r, "usage_metadata", None), "prompt_token_count", "candidates_token_count")
        try:
            return schema.model_validate(json.loads(r.text or ""))
        except (json.JSONDecodeError, ValidationError):
            return None


class OfflineBlocked:
    """A cloud provider while OFFLINE=true: never available, never called. Explanations use the templates."""

    def __init__(self, name: str, reason: str):
        self.name, self.reason, self.model = name, reason, None
        self.last_usage = None

    def is_available(self, timeout: float | None = None) -> bool:
        return False

    def generate(self, *a, **k):
        raise LLMUnavailable(self.reason)

    def generate_structured(self, *a, **k):
        raise LLMUnavailable(self.reason)


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


PROVIDERS = {"claude": ClaudeProvider, "anthropic": ClaudeProvider, "gemini": GeminiProvider,
             "google": GeminiProvider, "ollama": OllamaProvider}


def get_provider(name: str | None = None) -> LLMProvider:
    key = (name or os.environ.get("LLM_PROVIDER") or settings.llm_provider or "claude").strip().lower()
    if key not in PROVIDERS:
        raise ValueError(f"Unknown LLM_PROVIDER '{key}'. Use one of: claude, gemini, ollama.")
    if settings.offline:
        if PROVIDERS[key] is not OllamaProvider:
            return OfflineBlocked(key, f"OFFLINE=true: the cloud provider '{key}' is not used")
        host = httpx.URL(settings.ollama_base_url).host
        if host not in LOCAL_HOSTS:
            return OfflineBlocked(key, f"OFFLINE=true: Ollama must run on this machine, not {host}")
    return PROVIDERS[key]()


def try_generate(system: str, prompt: str, **kw) -> str | None:
    """Explanation text if a provider is up, else None. Use this where the LLM part is optional."""
    try:
        p = get_provider()
        return p.generate(system, prompt, **kw) if p.is_available() else None
    except Exception:
        return None
