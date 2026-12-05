"""HANDOVER.md: facts read from files (no model), model prose checked, CLAUDE.md links it, --no-handover turns it off."""
import json
import subprocess
from pathlib import Path

from brieflet.bootstrap import brief_controller
from brieflet.infrastructure.generic.handover_scanner import HandoverScanner
from brieflet.infrastructure.git_snapshot import GitSnapshot
from brieflet.presentation.cli import main

WORKFLOW = """name: Build Desktop
on:
  push:
    branches: [main, hotfix-rc]
  pull_request:
  workflow_dispatch:
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - run: echo ${{ secrets.SIGNING_CERT }} ${{ secrets.GITHUB_TOKEN }}
"""
FILES = {
    "package.json": json.dumps({"name": "shop", "workspaces": ["apps/*"], "engines": {"node": ">=24"},
                                "scripts": {"test": "jest", "lint": "eslint .", "postinstall": "x"},
                                "dependencies": {"express": "4"}}),
    "package-lock.json": "{}",
    "apps/web/package.json": json.dumps({"name": "web", "scripts": {"build:prod": "webpack --mode production",
                                                                  "start": "node server.js"},
                                         "dependencies": {"express": "4"}}),
    "apps/web/server.js": "require('express')",
    "apps/web/Dockerfile": "FROM node:24",
    ".nvmrc": "v24\n",
    ".github/workflows/build.yml": WORKFLOW,
    ".github/CODEOWNERS": "# owners\n/apps/web/ @acme/team-web\n*.yml @acme/team-ops @alice\n/apps/ @acme/team-web\n",
    "LICENSE": "MIT License\n\nPermission is hereby granted ...",
    ".env.example": "DB_URL=\n",
    "README.md": "# Shop",
    "Makefile": "build:\n\tnpm run build\n.PHONY: build\n",
}


class FakeLLM:
    small, write, paid, billing = "fake-small", "fake-write", False, "local"

    def __init__(self, handover=None):
        self.calls, self.handover = [], handover

    def estimate_usd(self, planned):
        return 0.0

    def ask_json(self, role, system, prompt, max_out):
        self.calls.append({"role": role, "prompt": prompt})
        if "HANDOVER.md" in system:
            return self.handover, ""
        if "name boxes" in system:
            return {"labels": {}}, ""
        if "AI_CONTEXT" in system:
            return {"overview": "A shop.", "how_they_talk": [], "where": []}, ""
        return {"title": "Use Express", "context": "c", "decision": "d", "consequences": "e", "confidence": "low"}, ""


def repo(tmp: Path) -> Path:
    r = tmp / "r"
    for path, txt in FILES.items():
        p = r / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"]):
        subprocess.run(["git", "-C", str(r), *c], check=True)
    return r


def test_scanner_reads_facts_from_files(tmp_path):
    f = HandoverScanner().scan(GitSnapshot(repo(tmp_path)))
    assert "Node v24 (`.nvmrc`)" in f.toolchain and "node >=24 (`package.json` engines)" in f.toolchain
    runs = {(c.where, c.run) for c in f.commands}
    assert {("", "npm ci"), ("", "npm test"), ("", "npm run lint"), ("apps/web", "npm run build:prod"),
            ("apps/web", "npm start"), ("", "make build")} <= runs
    assert ("", "npm run postinstall") not in runs                   # only the scripts a newcomer needs
    w = f.workflows[0]
    assert (w.name, w.file, w.branches) == ("Build Desktop", ".github/workflows/build.yml", ["main", "hotfix-rc"])
    assert w.triggers == ["push", "pull_request", "workflow_dispatch"]   # YAML's `on:` → True is handled
    assert f.ci_secrets == ["SIGNING_CERT"]                              # names only, GITHUB_TOKEN is built in
    assert f.owners_file == ".github/CODEOWNERS"
    assert f.owners[0].who == "@acme/team-web" and f.owners[0].paths == ["/apps/web/", "/apps/"]
    assert f.licenses == ["`LICENSE` (MIT)"]
    assert "apps/web/Dockerfile" in f.ship and f.env_files == [".env.example"] and "README.md" in f.docs


def test_init_writes_handover_and_links_it(tmp_path):
    r = repo(tmp_path)
    llm = FakeLLM({"summary": "A password manager shop.", "risks": ["Releases need `SIGNING_CERT`."],
                   "ask_outgoing_team": ["Who holds SIGNING_CERT?", "password: hunter2"],
                   "first_week": ["Run `npm ci`.", "Run `npm test`."]})
    job = brief_controller(r, llm, tmp_path / "out", log=lambda *a: None)
    res = job.run(job.plan())
    assert "HANDOVER.md" in res.files
    txt = (tmp_path / "out" / "HANDOVER.md").read_text()
    for part in ("## What this is", "A password manager shop.", "| `apps/web` | `npm run build:prod` |",
                 "| Build Desktop | `.github/workflows/build.yml` | push, pull_request, workflow_dispatch (push: `main`, `hotfix-rc`) |",
                 "`SIGNING_CERT`", "| `@acme/team-web` | 2 |", "## Decisions so far", "[0001](docs/decisions/0001-",
                 "`LICENSE` (MIT)", "- [ ] Who holds SIGNING_CERT?", "1. Run `npm ci`.", "Generated by"):
        assert part in txt, part
    assert "hunter2" not in txt                                          # secret-looking line dropped
    assert any("secret-looking" in n for n in res.notes)
    assert "[HANDOVER.md](HANDOVER.md)" in (tmp_path / "out" / "CLAUDE.md").read_text()
    prompt = next(c["prompt"] for c in llm.calls if "CI WORKFLOWS" in c["prompt"])
    assert "SIGNING_CERT" in prompt and "Use Express" in prompt           # facts + decision records reach the model


def test_no_model_answer_still_writes_facts_and_default_checklist(tmp_path):
    job = brief_controller(repo(tmp_path), FakeLLM(None), tmp_path / "out", log=lambda *a: None)
    res = job.run(job.plan())
    txt = (tmp_path / "out" / "HANDOVER.md").read_text()
    assert "summary not generated" in txt and "Secrets and signing keys" in txt and "npm run lint" in txt
    assert any("without model prose" in n for n in res.notes)


def test_no_handover_flag(tmp_path, monkeypatch):
    import brieflet.bootstrap as b
    monkeypatch.setattr(b, "language_model", lambda *a, **k: FakeLLM())
    out = tmp_path / "out"
    assert main(["init", str(repo(tmp_path)), "--out", str(out), "--no-handover"]) == 0
    assert not (out / "HANDOVER.md").exists()
    assert "HANDOVER.md" not in (out / "CLAUDE.md").read_text()          # no dead link


def test_section_plugin_adds_markdown_and_prompt(tmp_path):
    from brieflet.infrastructure.generic import handover_scanner as hs

    class Plugin:
        def scan(self, snapshot):
            return {"title": "CI/CD handover", "markdown": ["- runs on a self-hosted box"], "prompt": ["self-hosted runner"]}
    hs.register_section(Plugin())
    try:
        llm = FakeLLM({"summary": "s"})
        job = brief_controller(repo(tmp_path), llm, tmp_path / "out", log=lambda *a: None)
        job.run(job.plan())
    finally:
        hs._registered.clear()
    txt = (tmp_path / "out" / "HANDOVER.md").read_text()
    assert "## CI/CD handover\n\n- runs on a self-hosted box" in txt
    assert any("CI/CD HANDOVER:\n- self-hosted runner" in c["prompt"] for c in llm.calls)


def test_end_to_end_on_brieflets_own_repo(tmp_path, monkeypatch):
    """The manual test as a unit test: `brieflet init` on this very repo, model faked. Facts must be the real ones."""
    from brieflet.infrastructure.generic import handover_scanner as hs
    monkeypatch.setattr(hs, "_section_plugins", lambda: [])        # public facts only, even with Pro installed
    root = Path(__file__).resolve().parents[1]
    out = tmp_path / "out"
    llm = FakeLLM({"summary": "Brieflet writes short AI docs.", "risks": ["Docker push needs the registry login."],
                   "ask_outgoing_team": ["Who owns the ghcr.io package?"], "first_week": ["Run `pytest`."]})
    job = brief_controller(root, llm, out, log=lambda *a: None)
    res = job.run(job.plan())
    txt = (out / "HANDOVER.md").read_text()
    for part in ("# Handover", "## What this is", "Brieflet writes short AI docs.", "## Get it running",
                 "Python >=3.10 (`pyproject.toml`)", "| `.` | `pytest` |", "## Build, CI and release",
                 "`.github/workflows/tests.yml`", "`.github/workflows/docker.yml`", "`SPONSORS_PAT`", "- `Dockerfile`",
                 "## Who owns what", "## Decisions so far", "`LICENSE` (Apache-2.0)", "- Docker push needs the registry login.",
                 "- [ ] Who owns the ghcr.io package?", "1. Run `pytest`.", "`README.md`", "Generated by"):
        assert part in txt, part
    assert txt.index("## Get it running") < txt.index("## Build, CI and release") < txt.index("## Who owns what") \
        < txt.index("## Licensing") < txt.index("## Ask the outgoing team") < txt.index("## First week")
    assert "## CI/CD handover" not in txt and not any("cut" in n for n in res.notes)
    assert "[HANDOVER.md](HANDOVER.md)" in (out / "CLAUDE.md").read_text()
