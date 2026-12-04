"""Built-in self-hosted backends: a model server on another machine (--llm-url), no network, no cost."""
import types

import pytest

from brieflet.application.ports import ModelError
from brieflet.infrastructure.llm import backends
from brieflet.infrastructure.llm.gateway import ModelGateway


def fake_post(reply, seen):
    def post(url, json=None, headers=None, timeout=None):
        seen.append({"url": url, "body": json, "headers": headers or {}})
        return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: reply)
    return post


def test_ollama_on_another_machine(monkeypatch):
    import requests
    seen = []
    monkeypatch.setattr(requests, "post", fake_post({"message": {"content": '{"a": 1}'}, "prompt_eval_count": 7,
                                                     "eval_count": 3}, seen))
    g = ModelGateway("ollama", url="http://gpu-box:11434")
    assert g.ask_json("small", "sys", "hi", 50)[0] == {"a": 1}
    assert seen[0]["url"] == "http://gpu-box:11434/api/chat" and not g.paid and g.billing == "local"


def test_openai_compat_server(monkeypatch):
    import requests
    seen = []
    monkeypatch.setattr(requests, "post", fake_post({"choices": [{"message": {"content": '{"ok": true}'}}],
                                                     "usage": {"prompt_tokens": 11, "completion_tokens": 4}}, seen))
    monkeypatch.setenv("BRIEFLET_LLM_KEY", "k")
    g = ModelGateway("openai-compat", "qwen", "qwen-big", url="http://gpu-box:8080")
    assert g.ask_json("write", "sys", "hi", 50)[0] == {"ok": True}
    assert seen[0]["url"] == "http://gpu-box:8080/v1/chat/completions"
    assert seen[0]["body"]["model"] == "qwen-big" and seen[0]["headers"]["Authorization"] == "Bearer k"
    assert g.calls[0]["in"] == 11 and not g.paid and g.estimate_usd([("write", 100, 100)]) == 0.0


def test_openai_compat_url_with_v1_and_bad_reply(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "post", fake_post({"error": "nope"}, []))
    b = backends.OpenAICompatBackend("http://lmstudio.local:1234/v1/")
    assert b.url == "http://lmstudio.local:1234/v1"
    with pytest.raises(ModelError, match="unexpected reply"):
        b.complete("m", "s", "p", 10)


@pytest.mark.parametrize("url", ["https://api.openai.com", "https://openrouter.ai/api", "https://x.openai.azure.com"])
def test_openai_compat_refuses_paid_cloud_apis(url):
    with pytest.raises(ModelError, match="paid cloud API"):
        ModelGateway("openai-compat", "a", "b", url=url)


def test_openai_compat_needs_model_names():
    with pytest.raises(ModelError, match="--small-model"):
        ModelGateway("openai-compat", url="http://gpu-box:8080")


def test_url_on_a_backend_without_one():
    class NoUrl:
        paid, default_models = False, {"small": "s", "write": "w"}
    backends.register("no-url-test", NoUrl)
    with pytest.raises(ModelError, match="no --llm-url"):
        ModelGateway("no-url-test", url="http://x")
    assert ModelGateway("no-url-test").small == "s"


def test_cli_plan_with_remote_server_and_subscription_note(tmp_path, capsys):
    from brieflet.__main__ import main
    from tests.test_engine import repo

    class Sub:
        paid, billing, default_models = False, "subscription", {"small": "s", "write": "w"}
    backends.register("sub-test", Sub)
    r = repo(tmp_path)
    assert main(["init", str(r), "--llm", "sub-test", "--plan"]) == 0
    assert "uses your subscription" in capsys.readouterr().out
    assert main(["init", str(r), "--llm", "openai-compat", "--llm-url", "http://gpu-box:8080",
                 "--small-model", "a", "--write-model", "b", "--plan"]) == 0
    assert "Cost: $0 (local model)" in capsys.readouterr().out
