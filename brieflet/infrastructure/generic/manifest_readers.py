"""One reader per manifest type: manifest text → Project (name, language, dependencies, does it run).

No build, no package manager, no network: only the text of the file.
"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import PurePosixPath

from .projects import DEP_NAME, Project, normalize


def _package_json(text, d, f, folder) -> Project:
    j = json.loads(text)
    deps = [*j.get("dependencies", {}), *j.get("devDependencies", {}), *j.get("peerDependencies", {})]
    scripts = j.get("scripts") or {}
    runs = bool(j.get("bin")) or any(k in scripts for k in ("start", "serve"))
    p = Project(d, str(j.get("name") or folder), "javascript", f, deps, runs)
    p.runtime_deps = list(j.get("dependencies") or {})
    p.workspace_root = bool(j.get("workspaces")) and not d
    return p


def _pyproject(text, d, f, folder) -> Project:
    t = tomllib.loads(text)
    proj = t.get("project") or {}
    poetry = (t.get("tool") or {}).get("poetry") or {}
    deps = [m.group(1) for x in proj.get("dependencies") or [] if (m := DEP_NAME.match(x))]
    deps += [k for k in (poetry.get("dependencies") or {}) if k.lower() != "python"]
    for group in (proj.get("optional-dependencies") or {}).values():
        deps += [m.group(1) for x in group if (m := DEP_NAME.match(x))]
    runs = bool(proj.get("scripts") or poetry.get("scripts"))
    p = Project(d, str(proj.get("name") or poetry.get("name") or folder), "python", f, list(dict.fromkeys(deps)), runs)
    p.workspace_root = not d and bool(((t.get("tool") or {}).get("uv") or {}).get("workspace")) and not proj.get("dependencies")
    return p


def _setup_py(text, d, f, folder) -> Project:
    m = re.search(r"name\s*=\s*['\"]([^'\"]+)", text)
    deps = re.findall(r"['\"]([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:[<>=!~;\[][^'\"]*)?['\"]",
                      (re.search(r"install_requires\s*=\s*\[(.*?)\]", text, re.S) or [None, ""])[1])
    return Project(d, m.group(1) if m else folder, "python", f, deps, "entry_points" in text)


def _requirements(text, d, f, folder) -> Project:
    deps = [m.group(1) for l in text.splitlines() if not l.strip().startswith(("#", "-")) and (m := DEP_NAME.match(l))]
    return Project(d, folder, "python", f, deps)


def _go_mod(text, d, f, folder) -> Project:
    m = re.search(r"^module\s+(\S+)", text, re.M)
    deps = re.findall(r"^\s*(?:require\s+)?([a-z0-9.-]+\.[a-z]+/\S+)\s+v", text, re.M)
    return Project(d, m.group(1) if m else folder, "go", f, deps)


def _cargo(text, d, f, folder) -> Project:
    t = tomllib.loads(text)
    deps = [*(t.get("dependencies") or {}), *(t.get("dev-dependencies") or {})]
    pkg = t.get("package") or {}
    p = Project(d, str(pkg.get("name") or folder), "rust", f, deps, bool(t.get("bin")))
    p.workspace_root = not pkg and bool(t.get("workspace"))
    return p


def _pom(text, d, f, folder) -> Project:
    body = re.sub(r"<parent>.*?</parent>", "", text, flags=re.S)
    m = re.search(r"<artifactId>([^<]+)</artifactId>", body)
    deps = re.findall(r"<dependency>.*?<artifactId>([^<]+)</artifactId>", body, re.S)
    p = Project(d, m.group(1) if m else folder, "java", f, deps)
    p.workspace_root = "<modules>" in body and not deps
    return p


def gradle(text, d, f, folder) -> Project:
    deps = re.findall(r"""(?:implementation|api|compile)\s*\(?\s*['"][^:'"]+:([^:'"]+)""", text)
    deps += re.findall(r"""project\(\s*['"]:([^'"]+)['"]""", text)
    return Project(d, folder, "java", f, deps, "application" in text or "org.springframework.boot" in text)


def _csproj(text, d, f, folder) -> Project:
    deps = re.findall(r'PackageReference\s+Include="([^"]+)"', text)
    runs = "Microsoft.NET.Sdk.Web" in text or re.search(r"<OutputType>\s*(Win)?Exe", text) is not None
    p = Project(d, PurePosixPath(f).stem, "csharp" if f.endswith(".csproj") else "fsharp", f, deps, runs)
    p.refs = [str(PurePosixPath(normalize(f"{d}/{r.replace(chr(92), '/')}")).parent) for r in
              re.findall(r'ProjectReference\s+Include="([^"]+)"', text)]   # resolved by the scanner
    return p


def _composer(text, d, f, folder) -> Project:
    j = json.loads(text)
    return Project(d, str(j.get("name") or folder), "php", f, [*j.get("require", {}), *j.get("require-dev", {})])


def _gemfile(text, d, f, folder) -> Project:
    return Project(d, folder, "ruby", f, re.findall(r"^\s*gem\s+['\"]([^'\"]+)", text, re.M))


READERS = {"package.json": _package_json, "pyproject.toml": _pyproject, "setup.py": _setup_py,
           "setup.cfg": lambda t, d, f, n: Project(d, (re.search(r"^name\s*=\s*(\S+)", t, re.M) or [None, n])[1],
                                                   "python", f),
           "requirements.txt": _requirements, "go.mod": _go_mod, "Cargo.toml": _cargo, "pom.xml": _pom,
           "composer.json": _composer, "Gemfile": _gemfile, "*.csproj": _csproj}
LANG = {"package.json": "javascript", "pyproject.toml": "python", "setup.py": "python", "setup.cfg": "python",
        "requirements.txt": "python", "go.mod": "go", "Cargo.toml": "rust", "pom.xml": "java",
        "build.gradle": "java", "build.gradle.kts": "java", "composer.json": "php", "Gemfile": "ruby", "*.csproj": "csharp"}
