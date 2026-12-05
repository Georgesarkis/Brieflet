"""Composition root (like Program.cs): the only place that picks concrete classes for the ports."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .application.generate_brief import GenerateBrief
from .application.pr_docs import UpdatePrDocs
from .application.ports import LanguageModel
from .infrastructure.dotnet.aspire_scanner import AspireScanner
from .infrastructure.dotnet.decision_scanner import DotnetDecisionScanner
from .infrastructure.folder import DiskFolder
from .infrastructure.generic.decision_scanner import GenericDecisionScanner
from .infrastructure.generic.handover_scanner import HandoverScanner
from .infrastructure.generic.workspace_scanner import WorkspaceScanner
from .infrastructure.git_snapshot import GitSnapshot
from .infrastructure.git_worktree import GitWorktree
from .infrastructure.scanners import AllDecisions, FirstFound
from .infrastructure.llm.gateway import ModelGateway
from .presentation.brief_controller import BriefController
from .presentation.views.footer import footer_from_env


def brief_controller(repo: Path, model: LanguageModel, out: Path | None = None, rev: str = "HEAD",
                     footer: bool | None = None, log: Callable[[str], None] = print,
                     handover: bool = True) -> BriefController:
    repo = Path(repo).resolve()
    out = Path(out).resolve() if out else repo
    components = FirstFound(AspireScanner(), WorkspaceScanner())          # .NET Aspire first, then any language
    decisions = AllDecisions(DotnetDecisionScanner(), GenericDecisionScanner())
    use_case = GenerateBrief(GitSnapshot(repo, rev), components, decisions, model,
                             DiskFolder(repo), writes_into_repo=out == repo, log=log,
                             handover=HandoverScanner() if handover else None)
    return BriefController(use_case, DiskFolder(out), footer_from_env() if footer is None else footer)


def language_model(backend: str, small: str | None = None, write: str | None = None) -> LanguageModel:
    """Raises ModelError for an unknown backend or missing model names."""
    return ModelGateway(backend, small, write)


def pr_docs(repo: Path, write_docs: Callable[[], list[str]]) -> UpdatePrDocs:
    """PR bot: commits only the files `write_docs` (a `brieflet init` run) wrote, as github-actions[bot]."""
    return UpdatePrDocs(GitWorktree(Path(repo).resolve()), write_docs)
