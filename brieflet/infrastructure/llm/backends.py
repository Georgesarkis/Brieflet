"""One HTTP call per backend: (model, system, prompt, max_out) → (text, input tokens, output tokens).

Brieflet is local-first: the built-in backend is Ollama, free, on your machine. Other backends are plugins: a
package registers a class under the `brieflet.llm_backends` entry point group (or calls `register()`), with
`complete()`, `default_models = {"small": ..., "write": ...}`, `prices = {model: (usd_in, usd_out) per 1M}` and
`paid = True`. A plugin backend counts as paid unless it says `paid = False`. A backend may also say
`billing = "subscription"` (free per call, uses the user's own plan limits; the CLI says so instead of "$0 local").

Both built-ins are self-hosted and free: `ollama` and `openai-compat` (llama.cpp server, vLLM, LM Studio, LocalAI…).
Either can run on another machine (a GPU box on your network): `--llm-url http://gpu-box:11434`.
"""
from __future__ import annotations

import os
from importlib.metadata import entry_points

from ...application.ports import ModelError

GROUP = "brieflet.llm_backends"


class OllamaBackend:
    paid = False
    default_models = {"small": "qwen3.5:9b", "write": "hf.co/prism-ml/Bonsai-27B-gguf:Q1_0"}
    prices: dict = {}

    def __init__(self, url: str | None = None, num_ctx: int = 12288, timeout_s: int = 300):
        self.url = url or os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.num_ctx, self.timeout_s = num_ctx, timeout_s

    def complete(self, model: str, system: str, prompt: str, max_out: int) -> tuple[str, int, int]:
        import requests
        body = {"model": model, "stream": False, "think": False, "format": "json",
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                "options": {"num_ctx": self.num_ctx, "temperature": 0, "num_predict": max_out}}
        try:
            r = requests.post(f"{self.url}/api/chat", json=body, timeout=self.timeout_s)
            r.raise_for_status()
        except requests.RequestException as e:
            raise ModelError(f"ollama: {e}") from e
        d = r.json()
        return d["message"]["content"].strip(), d.get("prompt_eval_count") or 0, d.get("eval_count") or 0


# Hosted, pay-per-token APIs speak the same protocol. They are not "local": use a Pro plugin backend for those.
HOSTED_APIS = ("api.openai.com", "api.anthropic.com", "openrouter.ai", "api.groq.com", "api.together.xyz",
               "api.mistral.ai", "api.deepseek.com", "generativelanguage.googleapis.com", "api.x.ai",
               "api.fireworks.ai", "openai.azure.com", "models.inference.ai.azure.com", "models.github.ai")


class OpenAICompatBackend:
    """Any self-hosted server with the OpenAI chat API: llama.cpp `llama-server`, vLLM, LM Studio, LocalAI, Ollama's /v1.

    The URL is the server root (`http://gpu-box:8080`) or its `/v1`. Optional key in BRIEFLET_LLM_KEY (vLLM `--api-key`).
    No default models: the names depend on the server, so pass --small-model / --write-model.
    """
    paid = False
    default_models: dict = {"small": None, "write": None}
    prices: dict = {}

    def __init__(self, url: str | None = None, timeout_s: int = 300):
        from urllib.parse import urlparse
        url = (url or os.environ.get("BRIEFLET_LLM_URL") or "http://localhost:8080").rstrip("/")
        host = (urlparse(url).hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in HOSTED_APIS):
            raise ModelError(f"openai-compat is for self-hosted servers; {host} is a paid cloud API (Brieflet Pro backends)")
        self.url = url if url.endswith("/v1") else url + "/v1"
        self.key, self.timeout_s = os.environ.get("BRIEFLET_LLM_KEY"), timeout_s

    def complete(self, model: str, system: str, prompt: str, max_out: int) -> tuple[str, int, int]:
        import requests
        body = {"model": model, "temperature": 0, "max_tokens": max_out, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            r = requests.post(f"{self.url}/chat/completions", json=body, headers=headers, timeout=self.timeout_s)
            r.raise_for_status()
            d = r.json()
            text = d["choices"][0]["message"].get("content") or ""
        except requests.RequestException as e:
            raise ModelError(f"openai-compat: {e}") from e
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ModelError(f"openai-compat: unexpected reply ({e})") from e
        u = d.get("usage") or {}
        return text.strip(), u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0


BUILT_IN = {"ollama": OllamaBackend, "openai-compat": OpenAICompatBackend}
_registered: dict[str, type] = {}


def register(name: str, cls: type) -> None:
    """Add a backend at runtime (plugins without packaging, tests)."""
    _registered[name] = cls


def _plugins() -> dict:
    return {ep.name: ep for ep in entry_points(group=GROUP)}


def available() -> list[str]:
    return sorted({*BUILT_IN, *_registered, *_plugins()})


def backend_class(name: str) -> type:
    if name in BUILT_IN:
        return BUILT_IN[name]
    if name in _registered:
        return _registered[name]
    ep = _plugins().get(name)
    if ep is None:
        raise ModelError(f"unknown backend {name}. Installed: {', '.join(available())}")
    return ep.load()
