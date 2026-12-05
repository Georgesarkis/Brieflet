"""What the models are asked. System prompts + the evidence each prompt carries."""
from __future__ import annotations

from ..domain.components import ComponentGraph
from ..domain.decisions import DecisionCandidate, DecisionRecord
from ..domain.handover import HandoverFacts

LABEL_SYSTEM = """You name boxes in a software architecture diagram. For each box give a label of 2-4 plain words saying
what it does for the user or the system (e.g. "Online store UI", "Shopping basket", "Product catalog", "Event bus").
No quotes, no brackets, no product names that are not in the input.
Answer ONLY with JSON: {"labels": {"<id>": "<label>"}}"""

DECISION_SYSTEM = """You write an Architecture Decision Record (ADR) for a software repo from the evidence given
(commit messages, changed files, code excerpts). Write only what the evidence supports; when you have to
guess the motive, say "probably". Short plain sentences. No markdown headings, no code blocks.
Answer ONLY with JSON: {"title": "<max 10 words, imperative, e.g. Add a wishlist service>",
"context": "<2-4 sentences: the situation and the need>", "decision": "<2-4 sentences: what was decided and how it is built>",
"consequences": "<2-4 sentences: good and bad effects>", "confidence": "low|medium|high"}"""

CONTEXT_SYSTEM = """You write the overview part of AI_CONTEXT.md, a SHORT guide an AI coding assistant reads before it works on
this repo. You get the component table (from code) and the top folders.
Rules: plain sentences, only facts from the input, real folder paths from the input only.
Answer ONLY with JSON: {"overview": "<3-5 sentences: what the system is and its main parts>",
"how_they_talk": ["<one line per communication style, e.g. WebApp calls basket-api over gRPC>"],
"where": [{"topic": "<what a developer looks for, e.g. checkout flow>", "paths": ["src/..."]}]}  (max 12 where entries)"""

HANDOVER_SYSTEM = """You write parts of HANDOVER.md for a team that takes over this repo tomorrow, when the people who built it
leave. You get facts read from the code: components, run commands, toolchain, CI workflows, the secret names CI uses,
code owners, licenses, shipping files and decision records. Plain short sentences, only facts from the input; when you
guess, say "probably". Name real files from the input in backticks. Never invent people, URLs or secret values.
Answer ONLY with JSON: {"summary": "<3-5 sentences: what the system is, who uses it, its main parts>",
"risks": ["<max 8: a sharp edge or risk the new team will hit, each tied to a fact from the input>"],
"ask_outgoing_team": ["<max 8: what the code can't tell and must be handed over: accesses, the named secrets,
environments, release steps, open work>"], "first_week": ["<5-7 concrete steps, in order, using the commands given>"]}"""

# Asked at the end of a question so the assistant reports what the docs were missing (benchmark learning pass).
LEARNED_ASK = ("\n\n(After your answer: if the project docs did not already contain what you needed and you had to search "
               "the code, end with a block that starts with the line LEARNED: followed by up to 3 lines in the form "
               "'- <fact, max 25 words> → `path/to/file`'. If the docs were enough, end with the line LEARNED: none)")

MAX_OUT = {"labels": 400, "context": 1200, "decision": 900, "handover": 1500}
MAX_HANDOVER_PROMPT = 9000
MAX_FOLDERS = 60
NOT_CODE = {"node_modules", "vendor", "dist", "build", "target", "obj", "bin", "__pycache__"}


def component_table(graph: ComponentGraph, labels: dict[str, str]) -> list[str]:
    """Markdown rows | Box | What it is | Where | Talks to |, shared by the prompt and AI_CONTEXT.md."""
    return [f"| {c.name} | {graph.label_for(c, labels)} | " + (f"`{c.path}`" if c.path else c.tech or "")
            + f" | {graph.talks_to(c.id) or '—'} |" for c in graph.components]


def label_prompt(graph: ComponentGraph) -> str:
    lines = []
    for c in graph.components:
        talks = [l.target + (f" ({l.label})" if l.label else "") for l in graph.outgoing(c.id)]
        lines.append(f"- id {c.id}: name {c.name}, kind {c.kind}" + (f", folder {c.path}" if c.path else "")
                     + (f", entry {c.entry}" if c.entry else "")
                     + (f", tech {c.tech}" if c.tech else "")
                     + (f", packages {', '.join(c.packages[:8])}" if c.packages else "")
                     + (f", talks to {', '.join(talks)}" if talks else ""))
    return "BOXES:\n" + "\n".join(lines)


def top_folders(files: list[str], limit: int = MAX_FOLDERS) -> list[str]:
    """Folders up to two levels deep, the ones with most files first (any language: src/, packages/, apps/, cmd/, …)."""
    counts: dict[str, int] = {}
    for f in files:
        parts = f.split("/")
        top = parts[:min(2, len(parts) - 1)]
        if top and not any(p.startswith(".") or p in NOT_CODE for p in top):
            d = "/".join(top)
            counts[d] = counts.get(d, 0) + 1
    parents = {d.split("/")[0] for d in counts if "/" in d}
    leaves = [d for d in counts if d not in parents]   # "tests/X" makes "tests" redundant
    return sorted(sorted(leaves, key=lambda d: -counts[d])[:limit])


def context_prompt(graph: ComponentGraph, labels: dict[str, str], files: list[str]) -> str:
    return ("COMPONENT TABLE (from code):\n| Box | What it is | Where | Talks to |\n" + "\n".join(component_table(graph, labels))
            + "\n\nTOP FOLDERS:\n" + "\n".join(top_folders(files)))


def decision_prompt(c: DecisionCandidate) -> str:
    commits = "\n".join(f"- {x}" for x in c.commits) or "(no commit history available)"
    return (f"WHAT THE CODE SHOWS: {c.type}: {c.reason}\n\nCOMMITS THAT ADDED THE EVIDENCE:\n{commits}\n\n"
            "EVIDENCE FILES:\n" + "\n".join(c.evidence) + f"\n\nCODE EXCERPT:\n{c.excerpt[:5000]}")


def handover_prompt(f: HandoverFacts, graph: ComponentGraph, labels: dict[str, str],
                    decisions: list[DecisionRecord]) -> str:
    """Compact facts for the handover writer: fits a small local model's context."""
    def block(title: str, rows: list[str]) -> str:
        return f"{title}:\n" + ("\n".join(f"- {r}" for r in rows) if rows else "- (none found)")
    parts = [
        block("COMPONENTS", [f"{c.name} ({graph.label_for(c, labels)})" + (f" in {c.path}" if c.path else "")
                             for c in graph.components]),
        block("TOOLCHAIN", f.toolchain),
        block("RUN COMMANDS (folder: command = what it does)",
              [f"{c.where or '.'}: {c.run}" + (f" = {c.does}" if c.does else "") for c in f.commands]),
        block("CI WORKFLOWS", [f"{w.file} \"{w.name}\" on {', '.join(w.triggers) or '?'}"
                               + (f" (push branches: {', '.join(w.branches)})" if w.branches else "") for w in f.workflows]
              + [f"{x} (other CI)" for x in f.other_ci]),
        block("SECRET NAMES USED BY CI", f.ci_secrets),
        block(f"CODE OWNERS ({f.owners_file})" if f.owners_file else "CODE OWNERS",
              [f"{o.who}: {len(o.paths)} paths, e.g. {', '.join(o.paths[:3])}" for o in f.owners[:12]]),
        block("LICENSES", f.licenses),
        block("SHIPPING FILES", f.ship),
        block("ENV TEMPLATES", f.env_files),
        block("DECISION RECORDS", [f"{d.title} (confidence {d.confidence})" for d in decisions]),
        *[block(x.title.upper(), x.prompt) for x in f.extra if x.prompt],
    ]
    return "\n\n".join(parts)[:MAX_HANDOVER_PROMPT]
