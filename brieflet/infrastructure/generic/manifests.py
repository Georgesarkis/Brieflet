"""Find the package manifests of any language in a repo and read them into Project records (one per folder).

Manifest types: package.json, pyproject.toml / setup.py / setup.cfg / requirements.txt, go.mod, Cargo.toml,
pom.xml, build.gradle(.kts), *.csproj / *.fsproj, composer.json, Gemfile (readers in manifest_readers.py).
"""
from __future__ import annotations

import tomllib
from pathlib import PurePosixPath

from .manifest_readers import LANG, READERS, gradle
from .projects import ENTRY_FILES, Project, is_runner, skipped

MANIFESTS = ("package.json", "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "go.mod", "Cargo.toml",
             "pom.xml", "build.gradle", "build.gradle.kts", "*.csproj", "composer.json", "Gemfile")


def read_projects(snapshot) -> list[Project]:
    """One Project per folder (first manifest wins in MANIFESTS order), root workspaces flagged."""
    by_dir: dict[str, Project] = {}
    for f in sorted((f for f in snapshot.files if manifest_kind(f) and not skipped(f)),
                    key=lambda f: MANIFESTS.index(manifest_kind(f))):
        d = str(PurePosixPath(f).parent) if "/" in f else ""
        if d in by_dir:
            by_dir[d].deps += [x for x in _read(snapshot, f, d).deps if x not in by_dir[d].deps]
            continue
        p = _read(snapshot, f, d)
        if p.lang == "python" and PurePosixPath(f).name == "requirements.txt" and not _has(snapshot, d, ".py"):
            continue
        if p.lang == "javascript" and snapshot.has(f"{d}/tsconfig.json".lstrip("/")):
            p.lang = "typescript"
        by_dir[d] = p
    for p in by_dir.values():
        p.entry = next((f"{p.dir}/{e}".lstrip("/") for e in ENTRY_FILES if snapshot.has(f"{p.dir}/{e}".lstrip("/"))),
                       p.entry)
        p.dockerfile = next((f for f in (f"{p.dir}/Dockerfile".lstrip("/"),) if snapshot.has(f)), None)
        runtime = p.deps if p.runtime_deps is None else p.runtime_deps
        p.runs = p.runs or bool(p.dockerfile) or any(is_runner(x) for x in runtime) or _entry_runs(p)
    return list(by_dir.values())


def manifest_kind(f: str) -> str | None:
    """'src/Api/Api.csproj' → '*.csproj'; 'a/package.json' → 'package.json'; else None."""
    name = PurePosixPath(f).name
    if name in MANIFESTS:
        return name
    return "*.csproj" if name.endswith((".csproj", ".fsproj")) else None


def _entry_runs(p: Project) -> bool:
    return bool(p.entry) and PurePosixPath(p.entry).name not in ("index.js", "main.js", "main.ts")


def _has(snapshot, d: str, ext: str) -> bool:
    pre = f"{d}/" if d else ""
    return any(f.startswith(pre) and f.endswith(ext) and f.count("/") <= pre.count("/") + 2 for f in snapshot.files)


def _read(snapshot, f: str, d: str) -> Project:
    text = snapshot.read(f) or ""
    kind = manifest_kind(f) or ""
    folder = PurePosixPath(d).name or "root"
    reader = READERS.get(kind) or (gradle if kind.startswith("build.gradle") else None)
    try:
        return reader(text, d, f, folder)
    except (ValueError, TypeError, AttributeError, tomllib.TOMLDecodeError):
        return Project(d, folder, LANG.get(kind, "?"), f)

