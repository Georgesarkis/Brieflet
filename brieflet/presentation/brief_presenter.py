"""Presenter: a Brief (data from the use case) → {relative path: Markdown text}."""
from __future__ import annotations

from ..application.generate_brief import Brief
from ..domain.learned import FILE as LEARNED
from .views import agents_md, ai_context_md, claude_md, components_md, decisions_md, handover_md, learned_md
from .views.footer import with_footer

NO_FOOTER = {claude_md.FILE, agents_md.FILE, LEARNED}  # pointers stay pure; assistants append to LEARNED.md


def present(brief: Brief, footer: bool) -> dict[str, str]:
    files = {components_md.FILE: components_md.render(brief.graph, brief.labels)}
    files[ai_context_md.FILE], cut = ai_context_md.render(brief.graph, brief.labels, brief.context, bool(brief.decisions))
    if cut:
        brief.notes.append(f"AI_CONTEXT cut to {ai_context_md.MAX_CHARS} chars")
    for r in brief.decisions:
        files[r.path] = decisions_md.render_record(r)
    if brief.decisions:
        files[decisions_md.INDEX] = decisions_md.render_index(brief.decisions)
    if brief.handover:
        files[handover_md.FILE], cut = handover_md.render(brief.handover, brief.graph, brief.decisions)
        if cut:
            brief.notes.append(f"HANDOVER cut to {handover_md.MAX_CHARS} chars")
    drop = ([] if brief.decisions else [claude_md.DECISIONS_LINE]) + ([] if brief.handover else [claude_md.HANDOVER_LINE])
    if brief.write_claude_md:                                    # no records / no handover → no dead link
        files[claude_md.FILE] = _without(claude_md.TEXT, drop)
    if brief.write_agents_md:
        files[agents_md.FILE] = _without(agents_md.TEXT, drop)
    files[LEARNED] = learned_md.render(brief.learned)
    if footer:
        files = {rel: txt if rel in NO_FOOTER else with_footer(txt) for rel, txt in files.items()}
    return files


def _without(text: str, lines: list[str]) -> str:
    for line in lines:
        text = text.replace(line, "")
    return text
