"""RepoSnapshot over git: reads files at one commit (no checkout, no build).

Git submodules are part of the repo: a checked-out submodule (`git submodule update --init`, or a clone at that path)
is read at the commit the parent records, its files prefixed with the submodule path. One that isn't checked out
becomes a note, so the user knows a part of the code was not seen.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from ..application.ports import RepoUnreadable


class GitError(RepoUnreadable):
    pass


def _run(repo: Path, *args: str, text: bool = True, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=text, timeout=timeout)


class GitSnapshot:
    def __init__(self, repo: Path, rev: str = "HEAD"):
        self.repo, self.rev = Path(repo), rev
        self.files: list[str] = []
        self.notes: list[str] = []
        self._subs: dict[str, tuple[Path, str]] = {}     # "path/of/sub" → (its folder, commit), nested ones too
        self._list(self.repo, rev, "")
        self._set = set(self.files)
        self._cache: dict[str, str | None] = {}

    def _list(self, repo: Path, rev: str, prefix: str) -> None:
        r = _run(repo, "ls-tree", "-r", "-z", rev)
        if r.returncode != 0:
            raise GitError(f"git ls-tree: {r.stderr.strip()[-200:]}")
        for entry in filter(None, r.stdout.split("\0")):
            meta, path = entry.split("\t", 1)
            _mode, kind, sha = meta.split()
            if kind == "blob":
                self.files.append(prefix + path)
            elif kind == "commit":                                  # a submodule
                sub = repo / path
                if (sub / ".git").exists() and _run(sub, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0:
                    self._subs[prefix + path] = (sub, sha)
                    self._list(sub, sha, f"{prefix}{path}/")
                else:
                    self.notes.append(f"submodule {prefix}{path} not checked out, its code was skipped "
                                      f"(run: git submodule update --init --recursive)")

    def _owner(self, path: str) -> tuple[Path, str, str]:
        """(git folder, commit, path inside it) for a repo path; the deepest submodule wins."""
        for sub in sorted(self._subs, key=len, reverse=True):
            if path.startswith(sub + "/"):
                folder, sha = self._subs[sub]
                return folder, sha, path[len(sub) + 1:]
        return self.repo, self.rev, path

    def has(self, path: str) -> bool:
        return path in self._set

    def has_dir(self, path: str) -> bool:
        d = path.rstrip("/") + "/"
        return any(f.startswith(d) for f in self.files)

    def read(self, path: str) -> str | None:
        if path not in self._cache:
            self._cache[path] = self._show(path) if path in self._set else None
        return self._cache[path]

    def _show(self, path: str) -> str | None:
        folder, rev, inner = self._owner(path)
        r = _run(folder, "show", f"{rev}:{inner}", text=False)
        return r.stdout.decode("utf-8", "replace").lstrip("﻿") if r.returncode == 0 else None

    def commit_that_added(self, path: str) -> str | None:
        """'<sha> <date> <subject>' of the oldest commit that added the file; None without history."""
        folder, _rev, inner = self._owner(path)
        r = _run(folder, "log", "--diff-filter=A", "--format=%H %as %s", "--", inner, timeout=120)
        lines = r.stdout.strip().splitlines() if r.returncode == 0 else []
        return lines[-1] if lines else None
