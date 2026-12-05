"""brieflet init with a fake model on a tiny Aspire repo: no network, no cost."""
import json
import subprocess
from pathlib import Path

from brieflet.bootstrap import brief_controller
from brieflet.presentation.views.ai_context_md import FILE as AI_CONTEXT
from brieflet.presentation.views.components_md import FILE as COMPONENTS
from brieflet.presentation.views.decisions_md import INDEX as DECISIONS

APPHOST = '''var builder = DistributedApplication.CreateBuilder(args);
var redis = builder.AddRedis("redis");
var bus = builder.AddRabbitMQ("eventbus");
var basket = builder.AddProject<Projects.Basket_API>("basket-api").WithReference(redis).WithReference(bus);
var web = builder.AddProject<Projects.WebApp>("webapp").WithReference(basket);
builder.Build().Run();
'''


class FakeLLM:
    """LanguageModel port, offline."""
    small, write, paid, billing = "fake-small", "fake-write", False, "local"

    def __init__(self):
        self.calls = []

    def estimate_usd(self, planned):
        return 0.0

    def ask_json(self, role, system, prompt, max_out):
        self.calls.append({"role": role})
        if "name boxes" in system:
            return {"labels": {"webapp": "Online store UI", "basket_api": "Shopping basket"}}, ""
        if "AI_CONTEXT" in system:
            return {"overview": "A tiny shop.", "how_they_talk": ["webapp calls basket-api"],
                    "where": [{"topic": "basket", "paths": ["src/Basket.API"]}, {"topic": "ghost", "paths": ["src/Nope"]}]}, ""
        return {"title": "Use Redis for the basket", "context": "c", "decision": "d", "consequences": "e", "confidence": "medium"}, ""


def repo(tmp: Path) -> Path:
    r = tmp / "r"
    for path, txt in {"src/AppHost/AppHost.csproj": '<Project Sdk="Aspire.AppHost.Sdk"></Project>',
                      "src/AppHost/AppHost.cs": APPHOST,
                      "src/Basket.API/Basket.API.csproj": "<Project></Project>",
                      "src/Basket.API/Program.cs": 'builder.AddRedisClient("redis");',
                      "src/WebApp/WebApp.csproj": "<Project></Project>",
                      "src/WebApp/Program.cs": 'builder.Services.AddGrpcClient<B>(o => o.Address = new("http://basket-api"));'}.items():
        p = r / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(r), *c], check=True)
    return r


def test_init_writes_files(tmp_path):
    r = repo(tmp_path)
    out = tmp_path / "out"
    job = brief_controller(r, FakeLLM(), out, log=lambda *a: None)
    plan = job.plan()
    assert {c.name for c in plan.graph.components} == {"redis", "eventbus", "basket-api", "webapp"}
    res = job.run(plan)
    ctx = (out / AI_CONTEXT).read_text()
    assert "Online store UI" in ctx and "`src/Basket.API`" in ctx and "src/Nope" not in ctx
    assert any("ghost" in n for n in res.notes)
    assert "gRPC" in (out / COMPONENTS).read_text()
    assert (out / DECISIONS).exists() and (out / "CLAUDE.md").exists()
    assert not (r / AI_CONTEXT).exists()  # --out never touches the repo


class PaidBackend:
    """A plugin backend that costs money; must never be called without --yes."""
    default_models = {"small": "paid-small", "write": "paid-write"}
    prices = {"paid-small": (1.0, 2.0), "paid-write": (3.0, 6.0)}

    def complete(self, *a):
        raise AssertionError("paid backend called without --yes")


def test_paid_plugin_needs_yes(tmp_path, capsys):
    from brieflet.__main__ import main
    from brieflet.infrastructure.llm import backends
    backends.register("paid-test", PaidBackend)
    r = repo(tmp_path)
    assert main(["init", str(r), "--llm", "paid-test"]) == 2
    out = capsys.readouterr().out
    assert "Cost estimate" in out and "$" in out and "Refused" in out


def test_only_local_backend_built_in(tmp_path, capsys):
    from brieflet.__main__ import main
    from brieflet.infrastructure.llm import backends
    assert set(backends.BUILT_IN) == {"ollama"}
    assert main(["init", str(repo(tmp_path)), "--llm", "no-such-backend"]) == 2
    assert "unknown backend no-such-backend" in capsys.readouterr().out


def test_learned_kept_and_pruned(tmp_path):
    r = repo(tmp_path)
    (r / "LEARNED.md").write_text("# Learned\n\n- Basket uses Redis → `src/Basket.API/Program.cs` · 2026-11-20\n"
                                  "- Old thing → `src/Removed/Old.cs`\n")
    out = tmp_path / "out"
    res = brief_controller(r, FakeLLM(), out, log=lambda *a: None).run(brief_controller(r, FakeLLM(), out).plan())
    txt = (out / "LEARNED.md").read_text()
    assert "Basket uses Redis" in txt and "Old thing" not in txt
    assert any("src/Removed/Old.cs" in n for n in res.notes)
    claude = (out / "CLAUDE.md").read_text()
    assert "LEARNED.md" in claude and "had to search the code" in claude


def test_footer_on_by_default_and_can_be_turned_off(tmp_path, monkeypatch):
    from brieflet.presentation.views.footer import FOOTER
    r = repo(tmp_path)
    out = tmp_path / "on"
    brief_controller(r, FakeLLM(), out, log=lambda *a: None).run(brief_controller(r, FakeLLM(), out).plan())
    for f in (AI_CONTEXT, COMPONENTS, DECISIONS):
        assert (out / f).read_text().rstrip().endswith(FOOTER)
    assert FOOTER not in (out / "CLAUDE.md").read_text() and FOOTER not in (out / "LEARNED.md").read_text()
    off = tmp_path / "off"
    brief_controller(r, FakeLLM(), off, log=lambda *a: None, footer=False).run(brief_controller(r, FakeLLM(), off).plan())
    assert FOOTER not in (off / AI_CONTEXT).read_text()
    monkeypatch.setenv("BRIEFLET_FOOTER", "0")
    env = tmp_path / "env"
    brief_controller(r, FakeLLM(), env, log=lambda *a: None).run(brief_controller(r, FakeLLM(), env).plan())
    assert FOOTER not in (env / COMPONENTS).read_text()


def test_agents_md_pointer_for_other_agents(tmp_path):
    r = repo(tmp_path)
    out = tmp_path / "out"
    brief_controller(r, FakeLLM(), out, log=lambda *a: None).run(brief_controller(r, FakeLLM(), out).plan())
    agents = (out / "AGENTS.md").read_text()
    assert agents.startswith("# AGENTS.md") and "AI_CONTEXT.md" in agents and "LEARNED.md" in agents


def test_existing_pointer_files_are_kept(tmp_path):
    r = repo(tmp_path)
    (r / "AGENTS.md").write_text("team rules\n")
    job = brief_controller(r, FakeLLM(), None, log=lambda *a: None)
    job.run(job.plan())
    assert (r / "AGENTS.md").read_text() == "team rules\n"
    assert (r / "CLAUDE.md").read_text().startswith("# CLAUDE.md")


def test_subscription_plugin_says_so(tmp_path, capsys):
    """A free plugin on the user's own plan: no --yes needed, the CLI names the plan limits instead of 'local'."""
    from brieflet.__main__ import main
    from brieflet.infrastructure.llm import backends

    class Sub:
        paid, billing, default_models = False, "subscription", {"small": "s", "write": "w"}
    backends.register("sub-test", Sub)
    assert main(["init", str(repo(tmp_path)), "--llm", "sub-test", "--plan"]) == 0
    assert "uses your subscription" in capsys.readouterr().out


def test_every_model_call_failing_is_an_error_not_empty_docs(tmp_path, capsys):
    """A writer that can't run (CLI not found, not logged in, server down) must not 'succeed' with no model output."""
    from brieflet.__main__ import main
    from brieflet.application.ports import ModelError
    from brieflet.infrastructure.llm import backends

    class Broken:
        paid, default_models = False, {"small": "s", "write": "w"}

        def complete(self, *a):
            raise ModelError("claude: [WinError 193] %1 is not a valid Win32 application")
    backends.register("broken-test", Broken)
    r = repo(tmp_path)
    assert main(["init", str(r), "--llm", "broken-test"]) == 2
    out = capsys.readouterr().out
    assert "every model call failed" in out and "WinError 193" in out
    assert not (r / "AI_CONTEXT.md").exists()
