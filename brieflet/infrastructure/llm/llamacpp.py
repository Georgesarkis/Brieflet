"""A llama.cpp server (`llama-server`) on this machine, through its OpenAI-style API.

Used for local models that Ollama can't run, e.g. Ternary Bonsai 2.5 27B (needs a newer llama.cpp than Ollama ships).
Same machine only: the open core never sends code to another computer. A GPU box on the network is a Brieflet Pro
feature, so a non-local LLAMACPP_URL is ignored here.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse

from ...application.ports import ModelError

DEFAULT_URL = "http://127.0.0.1:8080"
SAME_MACHINE = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}   # the last one = the host, seen from Docker


def is_same_machine(url: str) -> bool:
    return (urlparse(url).hostname or "") in SAME_MACHINE


class LlamaCppServer:
    def __init__(self, url: str | None = None, timeout_s: int = 300, probe_s: float = 1.0):
        self.url = (url or os.environ.get("LLAMACPP_URL") or DEFAULT_URL).rstrip("/")
        self.timeout_s, self.probe_s = timeout_s, probe_s

    def models(self) -> list[str]:
        """Model ids the server serves; [] when there is no server (or it isn't on this machine)."""
        if not is_same_machine(self.url):
            return []
        import requests
        try:
            r = requests.get(f"{self.url}/v1/models", timeout=self.probe_s)
            r.raise_for_status()
            return [str(m["id"]) for m in r.json().get("data", []) if m.get("id")]
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            return []

    def complete(self, model: str, system: str, prompt: str, max_out: int) -> tuple[str, int, int]:
        import requests
        body = {"model": model, "temperature": 0, "max_tokens": max_out, "response_format": {"type": "json_object"},
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        try:
            r = requests.post(f"{self.url}/v1/chat/completions", json=body, timeout=self.timeout_s)
            r.raise_for_status()
            d = r.json()
            text = d["choices"][0]["message"]["content"] or ""
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
            raise ModelError(f"llama.cpp: {e}") from e
        usage = d.get("usage") or {}
        return text.strip(), usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
