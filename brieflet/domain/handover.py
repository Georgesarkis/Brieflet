"""Handover: what a team taking over a repo needs that a code map doesn't give (run, ship, owners, risks).

Facts are read from files (no model). The draft is what a model wrote from those facts; it is checked before use.
"""
from __future__ import annotations

from dataclasses import dataclass, field

FILE = "HANDOVER.md"


@dataclass
class Command:
    where: str          # folder ("" = repo root)
    name: str           # e.g. "build", "test"
    run: str            # what to type, e.g. "npm run build"
    does: str = ""      # the script body, shortened


@dataclass
class Workflow:
    file: str
    name: str
    triggers: list[str] = field(default_factory=list)    # push, pull_request, schedule, workflow_dispatch, …
    branches: list[str] = field(default_factory=list)    # push branches, when listed


@dataclass
class Owner:
    who: str                                             # @org/team or @user or e-mail
    paths: list[str] = field(default_factory=list)


@dataclass
class ExtraSection:
    """A section a plugin adds to HANDOVER.md (e.g. Brieflet Pro's CI/CD handover): its Markdown and the facts the
    model gets for the risks and checklists."""
    title: str
    markdown: list[str] = field(default_factory=list)
    prompt: list[str] = field(default_factory=list)


@dataclass
class HandoverFacts:
    toolchain: list[str] = field(default_factory=list)   # "Node 24 (`.nvmrc`)"
    commands: list[Command] = field(default_factory=list)
    workflows: list[Workflow] = field(default_factory=list)
    workflow_count: int = 0                              # all workflow files (the list above may be cut)
    other_ci: list[str] = field(default_factory=list)    # files of other CI systems
    ci_secrets: list[str] = field(default_factory=list)  # secret NAMES the CI uses (never values)
    owners: list[Owner] = field(default_factory=list)
    owners_file: str | None = None
    licenses: list[str] = field(default_factory=list)    # "LICENSE.txt (GPL-3.0)"
    ship: list[str] = field(default_factory=list)        # Dockerfiles, compose, Helm, Terraform, installers, …
    env_files: list[str] = field(default_factory=list)   # .env.example and friends
    docs: list[str] = field(default_factory=list)        # README / CONTRIBUTING / SECURITY files
    extra: list[ExtraSection] = field(default_factory=list)   # from `brieflet.handover_sections` plugins

    @property
    def is_empty(self) -> bool:
        return not any((self.toolchain, self.commands, self.workflows, self.other_ci, self.owners, self.licenses,
                        self.ship, self.env_files, self.docs))


@dataclass
class HandoverDraft:
    summary: str = ""
    risks: list[str] = field(default_factory=list)
    ask_outgoing_team: list[str] = field(default_factory=list)
    first_week: list[str] = field(default_factory=list)


# Things that are never in the code. Shown when the model gives no list, so the section is never empty.
ALWAYS_ASK = [
    "Admin access: source host (GitHub/GitLab/Azure DevOps) org and teams, CI, package registries, app stores, cloud accounts.",
    "Secrets and signing keys: where each CI secret and certificate lives, and who can rotate it.",
    "Environments: which servers or tenants exist (dev, test, prod), their URLs and how to reach them.",
    "The release routine: who releases, how often, how versions are bumped and rolled back.",
    "Open work: in-flight branches and pull requests, the issue board, known production bugs.",
]


@dataclass
class Handover:
    facts: HandoverFacts
    draft: HandoverDraft
