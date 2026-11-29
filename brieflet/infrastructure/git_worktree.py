"""Worktree port over git: status, commit and push of named files only (never `git add -A`)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .git_snapshot import GitError

# The identity GitHub uses for commits made with the workflow's GITHUB_TOKEN.
BOT_NAME = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"


class GitWorktree:
    def __init__(self, repo: Path, name: str = BOT_NAME, email: str = BOT_EMAIL, remote: str = "origin"):
        self.repo, self.name, self.email, self.remote = Path(repo), name, email, remote

    def _git(self, *args: str, timeout: int = 60) -> str:
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise GitError(f"git {args[0]}: {r.stderr.strip()[-300:]}")
        return r.stdout

    def head_subject(self) -> str:
        return self._git("log", "-1", "--format=%s").strip()

    def changed(self, paths: list[str]) -> list[str]:
        if not paths:
            return []
        out = self._git("status", "--porcelain", "--untracked-files=all", "--", *paths)
        return sorted({line[3:].strip().strip('"') for line in out.splitlines() if line.strip()})

    def commit(self, paths: list[str], message: str) -> str:
        self._git("add", "--", *paths)
        self._git("-c", f"user.name={self.name}", "-c", f"user.email={self.email}",
                  "commit", "-q", "-m", message, "--", *paths)
        return self._git("rev-parse", "--short", "HEAD").strip()

    def push(self, branch: str) -> None:
        self._git("push", self.remote, f"HEAD:refs/heads/{branch}", timeout=120)
