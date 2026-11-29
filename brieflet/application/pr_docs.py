"""Use case for the PR bot: write the brief into a PR branch and commit only Brieflet's own files.

Loop guard: if the branch's last commit is Brieflet's (marker in the subject), do nothing. Pushes made with the
workflow's GITHUB_TOKEN don't start new workflow runs either, so this is the second fence, not the only one.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .ports import Worktree

MARKER = "[brieflet]"
MESSAGE = f"docs: update AI context {MARKER}"


@dataclass
class PrDocsResult:
    status: str                       # "committed" | "unchanged" | "skipped"
    files: list[str] = field(default_factory=list)
    sha: str = ""
    reason: str = ""

    def as_dict(self) -> dict:
        return {"status": self.status, "files": self.files, "sha": self.sha, "reason": self.reason}


class UpdatePrDocs:
    def __init__(self, tree: Worktree, write_docs: Callable[[], list[str]]):
        """write_docs runs `brieflet init` into the working tree and returns the relative paths it wrote."""
        self.tree, self.write_docs = tree, write_docs

    def run(self, push_to: str | None = None) -> PrDocsResult:
        if MARKER in self.tree.head_subject():
            return PrDocsResult("skipped", reason="last commit is Brieflet's own")
        changed = self.tree.changed(self.write_docs())
        if not changed:
            return PrDocsResult("unchanged", reason="docs already up to date")
        sha = self.tree.commit(changed, MESSAGE)
        if push_to:
            self.tree.push(push_to)
        return PrDocsResult("committed", changed, sha)
