"""What Brieflet knows about one project (package) of any language, and the folder rules around it.

Pure data + rules: no reading of files here (manifests.py finds and reads the manifests).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SKIP_DIRS = {"node_modules", "vendor", "third_party", "dist", "build", "out", "target", "bin", "obj", ".git",
             ".venv", "venv", "__pycache__", "site-packages", "fixtures", "testdata", "__fixtures__", ".next"}
RUNNERS = {  # a dependency that means "this project is something that runs", not a library
    "express", "fastify", "koa", "@nestjs/core", "next", "nuxt", "@remix-run/node", "@sveltejs/kit", "vite",
    "react-scripts", "@angular/core", "hono", "electron", "fastapi", "flask", "django", "starlette", "aiohttp",
    "uvicorn", "gunicorn", "celery", "streamlit", "gin-gonic/gin", "labstack/echo", "gofiber/fiber", "actix-web",
    "axum", "rocket", "spring-boot-starter-web", "spring-boot-starter-webflux", "rails", "sinatra", "laravel/framework",
}
ENTRY_FILES = ("__main__.py", "manage.py", "main.py", "app.py", "wsgi.py", "asgi.py", "server.py", "main.go",
               "src/main.rs", "Program.cs", "server.js", "server.ts", "index.js", "main.ts", "main.js")
SIDE_DIRS = {"examples", "example", "samples", "sample", "test", "tests", "__tests__", "e2e", "docs", "benchmarks",
             "bench", "templates", "template", "demo", "demos", "playground", "scripts"}
DEP_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


@dataclass
class Project:
    dir: str                                   # "" = repo root
    name: str
    lang: str
    manifest: str
    deps: list[str] = field(default_factory=list)
    runs: bool = False                         # app/service/CLI, not only a library
    entry: str | None = None                   # first entry point file found
    dockerfile: str | None = None
    workspace_root: bool = False               # only lists other projects (npm workspaces, uv/cargo workspace, …)
    refs: list[str] = field(default_factory=list)   # internal project dirs it depends on by path (.csproj)
    runtime_deps: list[str] | None = None      # deps without dev-only ones, when the manifest tells them apart

    @property
    def key(self) -> str:
        return norm(self.name)


def normalize(path: str) -> str:
    """'src/Web/../ApplicationCore/x.csproj' → 'src/ApplicationCore/x.csproj'."""
    parts: list[str] = []
    for x in path.split("/"):
        if x == "..":
            if parts:
                parts.pop()
        elif x not in ("", "."):
            parts.append(x)
    return "/".join(parts)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.lower())


def skipped(path: str) -> bool:
    return any(p in SKIP_DIRS or p.startswith(".") and p not in (".github",) for p in path.split("/")[:-1])


def side(path: str) -> bool:
    """Examples, tests, docs, templates: real code, but not the system itself."""
    return any(p in SIDE_DIRS or p.startswith(("example", "sample", "demo")) for p in path.split("/"))


def main_part(items: list, path_of=lambda x: x) -> list:
    """Items outside example/test/doc folders; all items when that leaves none."""
    core = [x for x in items if not side(path_of(x))]
    return core or items

def is_runner(dep: str) -> bool:
    d = dep.lower()
    return d in RUNNERS or any(d.endswith("/" + r) for r in RUNNERS if "/" in r and not r.startswith("@"))
