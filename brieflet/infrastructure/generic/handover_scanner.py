"""Handover facts of any repo, read from files only (no build, no network, no model).

Run commands (package.json scripts, Makefile targets, language defaults), toolchain pins, CI workflows and the
secret names they use, CODEOWNERS, licenses, shipping files (Docker, Helm, Terraform, installers), env templates, docs.
"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import PurePosixPath

from importlib.metadata import entry_points

from ...domain.handover import Command, ExtraSection, HandoverFacts, Owner, Workflow
from .projects import skipped

MAX_DEPTH = 3            # folders deeper than this are not looked at for commands / ship files
MAX_COMMANDS = 30
MAX_PER_PROJECT = 6
MAX_WORKFLOWS = 25
SHIP_FIRST = re.compile(r"build|release|publish|deploy|test|lint|ci\b", re.I)
KEY_SCRIPTS = ("install", "setup", "start", "dev", "serve", "build", "test", "lint", "format", "check", "watch",
               "dist", "pack", "package", "release", "publish", "deploy", "migrate", "e2e", "storybook", "debug")
OTHER_CI = (".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", ".circleci/config.yml", "bitbucket-pipelines.yml",
            ".travis.yml", "appveyor.yml", ".drone.yml", "cloudbuild.yaml", "buildkite.yml", ".buildkite/pipeline.yml")
SHIP_NAMES = re.compile(r"(^|/)(Dockerfile[^/]*|docker-compose[^/]*\.ya?ml|compose\.ya?ml|Chart\.yaml|Procfile|"
                        r"fly\.toml|vercel\.json|netlify\.toml|app\.yaml|serverless\.ya?ml|electron-builder[^/]*\.json|"
                        r"snapcraft\.yaml|[^/]*\.flatpak[^/]*\.ya?ml|[^/]*\.nsi|installer\.nsh|[^/]*\.wxs|"
                        r"[^/]*\.tf|kustomization\.ya?ml|skaffold\.yaml|[^/]*\.bicep)$")
ENV_NAMES = re.compile(r"(^|/)(\.env\.(example|sample|template|dist)|[^/]*\.env\.example|example\.env|"
                       r"appsettings\.Development\.json|config\.example\.[a-z]+)$")
DOC_NAMES = re.compile(r"(^|/)(README|CONTRIBUTING|SECURITY|RELEASING|RELEASE|DEPLOY|DEPLOYMENT|MAINTAINERS)"
                       r"(\.[a-z]+)?$", re.I)
LICENSE_NAMES = re.compile(r"^(LICEN[SC]E|COPYING)[^/]*$", re.I)
LICENSE_KINDS = (("GNU AFFERO", "AGPL-3.0"), ("GNU LESSER", "LGPL"), ("GNU GENERAL PUBLIC LICENSE", "GPL"),
                 ("Apache License", "Apache-2.0"), ("MIT License", "MIT"), ("Permission is hereby granted", "MIT"),
                 ("Mozilla Public License", "MPL-2.0"), ("BSD", "BSD"), ("Business Source License", "BUSL"),
                 ("Elastic License", "Elastic"), ("Server Side Public License", "SSPL"))
SECRET_REF = re.compile(r"(?<![\w.-])secrets\.([A-Za-z_][A-Za-z0-9_]*)")   # not steps.get-secrets.outputs


PLUGIN_GROUP = "brieflet.handover_sections"
_registered: list = []


def register_section(plugin) -> None:
    """Add a section plugin at runtime (tests, plugins without packaging). A plugin has
    scan(snapshot) -> {"title": str, "markdown": [lines], "prompt": [lines]} or None."""
    _registered.append(plugin)


def _section_plugins() -> list:
    return [*_registered, *(ep.load()() for ep in entry_points(group=PLUGIN_GROUP))]


def depth(path: str) -> int:
    return path.count("/")


class HandoverScanner:
    def scan(self, snapshot) -> HandoverFacts:
        files = [f for f in snapshot.files if not skipped(f) or f.startswith(".github/")]
        facts = HandoverFacts()
        facts.toolchain = _toolchain(snapshot, files)
        facts.commands = _commands(snapshot, files)
        facts.workflows, facts.ci_secrets = _workflows(snapshot, files)
        facts.workflow_count = sum(1 for f in files if f.startswith(".github/workflows/") and f.endswith((".yml", ".yaml")))
        facts.other_ci = [f for f in OTHER_CI if snapshot.has(f)]
        facts.owners_file, facts.owners = _owners(snapshot)
        facts.licenses = _licenses(snapshot, files)
        facts.ship = [f for f in files if depth(f) <= MAX_DEPTH and SHIP_NAMES.search(f)][:25]
        facts.env_files = [f for f in files if ENV_NAMES.search(f)][:10]
        facts.docs = sorted((f for f in files if depth(f) <= 2 and DOC_NAMES.search(f)), key=lambda f: (depth(f), f))[:15]
        for plugin in _section_plugins():
            got = plugin.scan(snapshot)
            if isinstance(got, dict) and got.get("title"):
                facts.extra.append(ExtraSection(str(got["title"]), [str(x) for x in got.get("markdown") or []],
                                                [str(x) for x in got.get("prompt") or []]))
        return facts


# ---------------------------------------------------------------- toolchain
def _first_line(txt: str | None) -> str:
    return (txt or "").strip().splitlines()[0].strip() if (txt or "").strip() else ""


def _toolchain(snap, files: list[str]) -> list[str]:
    out: list[str] = []
    for f, what in ((".nvmrc", "Node"), (".node-version", "Node"), (".python-version", "Python"),
                    (".ruby-version", "Ruby"), (".java-version", "Java")):
        if v := _first_line(snap.read(f)):
            out.append(f"{what} {v} (`{f}`)")
    if v := snap.read(".tool-versions"):
        out += [f"{l.strip()} (`.tool-versions`)" for l in v.splitlines() if l.strip() and not l.startswith("#")][:6]
    pkg = _json(snap.read("package.json"))
    for k, v in (pkg.get("engines") or {}).items() if isinstance(pkg.get("engines"), dict) else []:
        out.append(f"{k} {v} (`package.json` engines)")
    if isinstance(pkg.get("packageManager"), str):
        out.append(f"{pkg['packageManager']} (`package.json` packageManager)")
    py = _toml(snap.read("pyproject.toml"))
    if rp := (py.get("project") or {}).get("requires-python"):
        out.append(f"Python {rp} (`pyproject.toml`)")
    for f in files:
        name = PurePosixPath(f).name
        if name in ("rust-toolchain.toml", "rust-toolchain") and depth(f) <= MAX_DEPTH:
            t = snap.read(f) or ""
            ch = (_toml(t).get("toolchain") or {}).get("channel") if name.endswith(".toml") else _first_line(t)
            if ch:
                out.append(f"Rust {ch} (`{f}`)")
        elif name == "go.mod" and depth(f) <= 1:
            if m := re.search(r"^go\s+(\S+)", snap.read(f) or "", re.M):
                out.append(f"Go {m.group(1)} (`{f}`)")
        elif name == "global.json" and depth(f) <= 1:
            if v := (_json(snap.read(f)).get("sdk") or {}).get("version"):
                out.append(f".NET SDK {v} (`{f}`)")
    return list(dict.fromkeys(out))[:12]


# ---------------------------------------------------------------- commands
def _commands(snap, files: list[str]) -> list[Command]:
    out: list[Command] = []
    pkgs = sorted((f for f in files if PurePosixPath(f).name == "package.json" and depth(f) <= MAX_DEPTH),
                  key=lambda f: (depth(f), f))
    lock = "yarn" if snap.has("yarn.lock") else "pnpm" if snap.has("pnpm-lock.yaml") else "npm"
    if pkgs and pkgs[0] == "package.json":
        out.append(Command("", "install", {"npm": "npm ci" if snap.has("package-lock.json") else "npm install",
                                           "yarn": "yarn install", "pnpm": "pnpm install"}[lock]))
    for f in pkgs:
        scripts = _json(snap.read(f)).get("scripts")
        if not isinstance(scripts, dict):
            continue
        d = str(PurePosixPath(f).parent) if "/" in f else ""
        picked = _pick_scripts(list(scripts))
        out += [Command(d, k, f"{lock} run {k}" if k not in ("test", "start") else f"{lock} {k}",
                        " ".join(str(scripts[k]).split())[:120]) for k in picked]
    if mk := snap.read("Makefile"):
        targets = [t for t in re.findall(r"^([A-Za-z][\w.-]*)\s*:(?!=)", mk, re.M) if not t.startswith(".")]
        out += [Command("", t, f"make {t}") for t in list(dict.fromkeys(targets))[:MAX_PER_PROJECT]]
    if jf := snap.read("justfile") or snap.read("Justfile"):
        out += [Command("", t, f"just {t}") for t in re.findall(r"^([A-Za-z][\w-]*)\s*[^:=\n]*:(?!=)", jf, re.M)[:MAX_PER_PROJECT]]
    if snap.has("Cargo.toml"):
        out += [Command("", "build", "cargo build"), Command("", "test", "cargo test")]
    if snap.has("go.mod"):
        out += [Command("", "build", "go build ./..."), Command("", "test", "go test ./...")]
    if any(f.endswith(".sln") or f.endswith(".slnx") for f in files if depth(f) <= 1):
        out += [Command("", "build", "dotnet build"), Command("", "test", "dotnet test")]
    py = _toml(snap.read("pyproject.toml"))
    if py:
        out.append(Command("", "install", 'pip install -e ".[dev]"' if "dev" in ((py.get("project") or {})
                                                                              .get("optional-dependencies") or {})
                           else "pip install -e ."))
        for name in list(((py.get("project") or {}).get("scripts") or {}))[:3]:
            out.append(Command("", "run", name, "console script from pyproject.toml"))
        if any(f.startswith("tests/") or "/tests/" in f for f in files):
            out.append(Command("", "test", "pytest"))
    return out[:MAX_COMMANDS]


def _pick_scripts(names: list[str]) -> list[str]:
    """The few scripts a newcomer needs: plain names (`build`, `test`) before variants (`build:bit:chrome`),
    shorter before longer, in the manifest's order."""
    keys = [k for k in names if _key_script(k)]
    best = sorted(keys, key=lambda k: (k.count(":"), len(k)))[:MAX_PER_PROJECT]
    return [k for k in keys if k in best]


def _key_script(name: str) -> bool:
    base = name.split(":")[0].lower()
    return base in KEY_SCRIPTS or base.startswith(("build", "test", "dist", "start", "dev"))


# ---------------------------------------------------------------- CI
def _workflows(snap, files: list[str]) -> tuple[list[Workflow], list[str]]:
    import yaml

    out: list[Workflow] = []
    secrets: dict[str, None] = {}
    for f in sorted(f for f in files if f.startswith(".github/workflows/") and f.endswith((".yml", ".yaml"))):
        txt = snap.read(f) or ""
        secrets.update(dict.fromkeys(s for s in SECRET_REF.findall(txt) if s != "GITHUB_TOKEN"))
        try:
            doc = yaml.safe_load(txt) or {}
        except yaml.YAMLError:
            out.append(Workflow(f, PurePosixPath(f).stem))
            continue
        if not isinstance(doc, dict):
            continue
        on = doc.get("on", doc.get(True))           # YAML 1.1 reads a bare `on:` key as True
        triggers = [on] if isinstance(on, str) else list(on) if isinstance(on, (list, dict)) else []
        branches = []
        if isinstance(on, dict) and isinstance(on.get("push"), dict):
            branches = [str(b) for b in on["push"].get("branches") or [] if isinstance(b, (str, int))]
        out.append(Workflow(f, str(doc.get("name") or PurePosixPath(f).stem)[:80], [str(t) for t in triggers], branches[:8]))
    # the ones a new team needs first (build/release/test, or runs on push to named branches), then the rest
    out.sort(key=lambda w: not (w.branches or SHIP_FIRST.search(f"{w.name} {w.file}")))
    return out[:MAX_WORKFLOWS], list(secrets)[:40]


# ---------------------------------------------------------------- owners, licenses
def _owners(snap) -> tuple[str | None, list[Owner]]:
    f = next((p for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS") if snap.has(p)), None)
    if not f:
        return None, []
    by: dict[str, list[str]] = {}
    for line in (snap.read(f) or "").splitlines():
        parts = line.split("#", 1)[0].split()
        if len(parts) < 2 or parts[0].startswith("["):
            continue
        for who in parts[1:]:
            if parts[0] not in by.setdefault(who, []):
                by[who].append(parts[0])
    owners = sorted((Owner(w, p) for w, p in by.items()), key=lambda o: -len(o.paths))
    return f, owners[:20]


def _licenses(snap, files: list[str]) -> list[str]:
    out = []
    for f in files:
        if depth(f) <= 2 and LICENSE_NAMES.match(PurePosixPath(f).name):
            head = (snap.read(f) or "")[:3000]
            kind = next((k for needle, k in LICENSE_KINDS if needle.lower() in head.lower()), None)
            out.append(f"`{f}`" + (f" ({kind})" if kind else ""))
    if not out and (lic := _json(snap.read("package.json")).get("license")):
        out.append(f"{lic} (`package.json`)")
    return out[:10]


# ---------------------------------------------------------------- helpers
def _json(txt: str | None) -> dict:
    try:
        d = json.loads(txt or "{}")
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _toml(txt: str | None) -> dict:
    try:
        return tomllib.loads(txt or "")
    except tomllib.TOMLDecodeError:
        return {}
