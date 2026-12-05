"""Local model choice: Bonsai 2.5 when this machine serves it (llama.cpp server or Ollama-compatible), else Bonsai 1-bit."""
import pytest
import requests

from brieflet.infrastructure.llm.backends import OllamaBackend
from brieflet.infrastructure.llm.llamacpp import LlamaCppServer, is_same_machine


class Reply:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


@pytest.fixture
def net(monkeypatch):
    """Fake HTTP: url prefix → JSON. Anything else = connection refused. Records POSTs."""
    routes, posts = {}, []

    def get(url, timeout):
        for prefix, data in routes.items():
            if url.startswith(prefix):
                return Reply(data)
        raise requests.ConnectionError(f"refused: {url}")

    def post(url, json, timeout):
        posts.append((url, json))
        if "/v1/chat/completions" in url:
            return Reply({"choices": [{"message": {"content": '{"ok": 1}'}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}})
        return Reply({"message": {"content": '{"ok": 2}'}, "prompt_eval_count": 5, "eval_count": 1})

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.delenv("LLAMACPP_URL", raising=False)
    return routes, posts


def backend():
    return OllamaBackend(url="http://localhost:11434")


def test_nothing_found_keeps_bonsai_1bit_from_ollama(net):
    b = backend()
    assert b.default_models == OllamaBackend.FALLBACK


def test_llamacpp_server_with_bonsai_becomes_the_writer(net):
    routes, posts = net
    routes["http://127.0.0.1:8080/v1/models"] = {"data": [{"id": "Ternary-Bonsai-2.5-27B-PTQ1_0.gguf"}]}
    b = backend()
    assert b.default_models == {"small": "qwen3.5:9b", "write": "Ternary-Bonsai-2.5-27B-PTQ1_0.gguf"}
    assert b.complete("Ternary-Bonsai-2.5-27B-PTQ1_0.gguf", "s", "p", 10) == ('{"ok": 1}', 7, 3)
    assert b.complete("qwen3.5:9b", "s", "p", 10) == ('{"ok": 2}', 5, 1)        # labels still go to Ollama
    assert posts[0][0].endswith("/v1/chat/completions") and posts[1][0].endswith("/api/chat")


def test_ollama_compatible_server_with_bonsai_25(net):
    routes, _ = net
    routes["http://localhost:11434/api/tags"] = {"models": [{"name": "qwen3.5:9b"}, {"name": "bonsai-2.5-27b:latest"}]}
    assert backend().default_models["write"] == "bonsai-2.5-27b:latest"


def test_other_llamacpp_model_is_not_picked_but_can_be_named(net):
    routes, posts = net
    routes["http://127.0.0.1:8080/v1/models"] = {"data": [{"id": "my-model.gguf"}]}
    b = backend()
    assert b.default_models == OllamaBackend.FALLBACK
    b.complete("my-model.gguf", "s", "p", 10)                                  # --write-model my-model.gguf
    assert posts[-1][0].endswith("/v1/chat/completions")


def test_llamacpp_only_on_this_machine(net, monkeypatch):
    routes, _ = net
    routes["http://gpu-box:8080/v1/models"] = {"data": [{"id": "bonsai.gguf"}]}
    monkeypatch.setenv("LLAMACPP_URL", "http://gpu-box:8080")
    assert LlamaCppServer().models() == []
    assert backend().default_models == OllamaBackend.FALLBACK
    assert is_same_machine("http://host.docker.internal:8080") and not is_same_machine("http://10.0.0.5:8080")
