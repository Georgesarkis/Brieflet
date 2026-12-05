"""One HTTP call per backend: (model, system, prompt, max_out) → (text, input tokens, output tokens).

Brieflet is local-first: the built-in backend is Ollama (plus a llama.cpp server on the same machine), free.
Other backends are plugins: a package registers a class under the `brieflet.llm_backends` entry point group (or calls `register()`), with
`complete()`, `default_models = {"small": ..., "write": ...}`, `prices = {model: (usd_in, usd_out) per 1M}` and
`paid = True`. A plugin backend counts as paid unless it says `paid = False`. A backend may also say
`billing = "subscription"` (free per call, uses the user's own plan limits; the CLI says so instead of "$0 local").
"""
from __future__ import annotations

import os
import re
from importlib.metadata import entry_points

from ...application.ports import ModelError
from .llamacpp import LlamaCppServer

GROUP = "brieflet.llm_backends"
BONSAI_25 = re.compile(r"bonsai[-_ ]?2\.5|bonsai25", re.I)   # an Ollama-compatible server that serves Bonsai 2.5


class OllamaBackend:
    """Local models: Ollama, plus a llama.cpp server on this machine when one is running.

    Default writer: Ternary Bonsai 27B ("Bonsai 2.5") when this machine serves it (a llama.cpp server with a Bonsai
    model, or an Ollama-compatible server that lists `bonsai-2.5…`), otherwise Bonsai 27B 1-bit from Ollama.
    """
    paid = False
    FALLBACK = {"small": "qwen3.5:9b", "write": "hf.co/prism-ml/Bonsai-27B-gguf:Q1_0"}
    default_models = FALLBACK
    prices: dict = {}

    def __init__(self, url: str | None = None, num_ctx: int = 12288, timeout_s: int = 300,
                 llamacpp: LlamaCppServer | None = None, detect: bool = True):
        self.url = url or os.environ.get("OLLAMA_URL", "http://localhost:11434")
        self.num_ctx, self.timeout_s = num_ctx, timeout_s
        self.llamacpp = llamacpp or LlamaCppServer(timeout_s=timeout_s)
        self.llamacpp_models: set[str] = set()
        self.default_models = dict(self.FALLBACK)
        if detect:
            self._find_ternary_bonsai()

    def _find_ternary_bonsai(self) -> None:
        self.llamacpp_models = set(self.llamacpp.models())
        on_llamacpp = sorted(m for m in self.llamacpp_models if "bonsai" in m.lower())
        on_ollama = [m for m in self._ollama_tags() if BONSAI_25.search(m)]
        if found := (on_llamacpp or on_ollama):
            self.default_models["write"] = found[0]

    def _ollama_tags(self) -> list[str]:
        import requests
        try:
            r = requests.get(f"{self.url}/api/tags", timeout=1.0)
            r.raise_for_status()
            return [str(m["name"]) for m in r.json().get("models", []) if m.get("name")]
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            return []

    def complete(self, model: str, system: str, prompt: str, max_out: int) -> tuple[str, int, int]:
        if model in self.llamacpp_models:
            return self.llamacpp.complete(model, system, prompt, max_out)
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


BUILT_IN = {"ollama": OllamaBackend}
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
