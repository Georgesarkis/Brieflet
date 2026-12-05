"""View: HANDOVER.md, what a team taking over the repo needs: run it, ship it, who owns what, decisions, risks.

Commands, CI, owners, licenses and files come from the code. Summary, risks and the two checklists are a model's.
"""
from __future__ import annotations

from ...domain.components import ComponentGraph
from ...domain.decisions import STATUS_INFERRED, DecisionRecord
from ...domain.handover import ALWAYS_ASK, FILE, Handover
from ...domain.learned import FILE as LEARNED
from .ai_context_md import FILE as AI_CONTEXT
from .components_md import FILE as COMPONENTS
from .decisions_md import INDEX as DECISIONS

MAX_CHARS = 20000
MAX_OWNERS = 12


def _cell(s: str) -> str:
    return s.replace("|", "\\|")


def _list(items: list[str], empty: str) -> list[str]:
    return [f"- {x}" for x in items] or [f"- {empty}"]


def render(h: Handover, graph: ComponentGraph, decisions: list[DecisionRecord]) -> tuple[str, bool]:
    """→ (markdown, was it cut to MAX_CHARS)."""
    f, d = h.facts, h.draft
    cmds = [f"| `{c.where or '.'}` | `{_cell(c.run)}` | {_cell(c.does) or '—'} |" for c in f.commands]
    flows = [f"| {_cell(w.name)} | `{w.file}` | {', '.join(w.triggers) or '—'}"
             + (f" (push: {', '.join(f'`{b}`' for b in w.branches)})" if w.branches else "") + " |" for w in f.workflows]
    owners = [f"| `{o.who}` | {len(o.paths)} | " + ", ".join(f"`{_cell(p)}`" for p in o.paths[:4]) + " |"
              for o in f.owners[:MAX_OWNERS]]
    recs = [f"| [{r.number}]({r.path}) | {r.title} | {r.confidence} |" for r in decisions]
    txt = "\n".join([
        "# Handover", "",
        "For the team taking over this repo. Commands, CI, owners, licenses and file lists are read from the code; "
        "the summary, risks and checklists are written by a model from those facts, so check them.", "",
        "## What this is", "", d.summary or "(summary not generated: the model gave no answer)", "",
        f"{len(graph.components)} components: see [{AI_CONTEXT}]({AI_CONTEXT}) (map + where to look for X) "
        f"and the diagram in [{COMPONENTS}]({COMPONENTS}).", "",
        "## Get it running", "", "**Toolchain**", "", *_list(f.toolchain, "no version pins found"), "",
        "**Commands**", "",
        *(["| Folder | Command | What it runs |", "|---|---|---|", *cmds] if cmds else ["- no run commands found"]), "",
        *(["**Environment templates**", "", *[f"- `{x}`" for x in f.env_files], ""] if f.env_files else []),
        "## Build, CI and release", "",
        *(["| Workflow | File | Runs on |", "|---|---|---|", *flows, ""] if flows else []),
        *([f"Plus {f.workflow_count - len(flows)} more in `.github/workflows/` (bots, triage, chores).", ""]
          if f.workflow_count > len(flows) else []),
        *([f"Other CI: " + ", ".join(f"`{x}`" for x in f.other_ci), ""] if f.other_ci else []),
        *([] if flows or f.other_ci else ["- no CI configuration found", ""]),
        *(["**Secrets the CI needs** (names only; the values live in the CI settings, not in the repo):", "",
           ", ".join(f"`{s}`" for s in f.ci_secrets), ""] if f.ci_secrets else []),
        *(["**Shipping files** (containers, installers, infrastructure):", "",
           *[f"- `{x}`" for x in f.ship], ""] if f.ship else []),
        *[line for x in f.extra for line in (f"## {x.title}", "", *x.markdown, "")],
        "## Who owns what", "",
        *([f"From `{f.owners_file}` (owners with the most paths first):", "",
           "| Owner | Paths | Examples |", "|---|---|---|", *owners, ""] if owners
          else ["- no CODEOWNERS file: ownership is not written down in the repo", ""]),
        "## Decisions so far", "",
        *([f"Decision records inferred from the code and commits (status: {STATUS_INFERRED}). "
           f"Full list: [{DECISIONS}]({DECISIONS}).", "", "| # | Decision | Confidence |", "|---|---|---|", *recs, ""]
          if recs else ["- no decision records yet", ""]),
        "## Licensing", "", *_list(f.licenses, "no license file found"), "",
        "## Risks and sharp edges", "", *_list(d.risks, "(not generated)"), "",
        "## Ask the outgoing team", "", "The code can't tell you these. Get them before the old team leaves:", "",
        *[f"- [ ] {x}" for x in (d.ask_outgoing_team or ALWAYS_ASK)], "",
        "## First week", "", *([f"{i}. {x}" for i, x in enumerate(d.first_week, 1)] or ["- (not generated)"]), "",
        "## More docs in the repo", "", *_list([f"`{x}`" for x in f.docs], "none found"),
        f"- Facts AI assistants found later: [{LEARNED}]({LEARNED})", ""])
    if len(txt) <= MAX_CHARS:
        return txt, False
    return txt[:MAX_CHARS].rsplit("\n", 1)[0] + "\n", True


__all__ = ["FILE", "render"]
