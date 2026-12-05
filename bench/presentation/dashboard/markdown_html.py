"""Small Markdown → HTML for our own generated docs (headings, lists, tables, bold, code, links, mermaid)."""
from __future__ import annotations

import html
import re

TABLE_RULE = re.compile(r"^\|[-| :]+\|$")
LIST_ITEM = re.compile(r"^\s*[-*]\s+")
HEADING = re.compile(r"^(#{1,4})\s+(.*)")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def md(text: str) -> str:
    """Small Markdown → HTML for our own generated docs (headings, lists, tables, bold, code, links, mermaid)."""
    out, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        for block in (_fence, _table, _list):
            if (hit := block(lines, i)) is not None:
                html_block, i = hit
                out.append(html_block)
                break
        else:
            if line := _line(lines[i]):
                out.append(line)
            i += 1
    return "\n".join(out)


def _inline(s: str) -> str:
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<span class="lnk">\1</span>', s)


def _fence(lines: list[str], i: int) -> tuple[str, int] | None:
    """```mermaid → a diagram block; any other ``` → a code block. Returns (html, next line)."""
    if not lines[i].startswith("```"):
        return None
    j = i + 1
    while j < len(lines) and not lines[j].startswith("```"):
        j += 1
    body = esc(chr(10).join(lines[i + 1:j]))
    if lines[i].startswith("```mermaid"):
        return f'<pre class="mermaid">{body}</pre>', j + 1
    return f"<pre><code>{body}</code></pre>", j + 1


def _table(lines: list[str], i: int) -> tuple[str, int] | None:
    if not (lines[i].startswith("|") and i + 1 < len(lines) and TABLE_RULE.match(lines[i + 1].strip())):
        return None
    head = [c.strip() for c in lines[i].strip().strip("|").split("|")]
    rows, j = [], i + 2
    while j < len(lines) and lines[j].startswith("|"):
        rows.append([c.strip() for c in lines[j].strip().strip("|").split("|")])
        j += 1
    return ('<div class="tw"><table><thead><tr>' + "".join(f"<th>{_inline(h)}</th>" for h in head) +
            "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) +
            "</tbody></table></div>"), j


def _list(lines: list[str], i: int) -> tuple[str, int] | None:
    if not LIST_ITEM.match(lines[i]):
        return None
    items = []
    while i < len(lines) and LIST_ITEM.match(lines[i]):
        items.append(f"<li>{_inline(LIST_ITEM.sub('', lines[i]))}</li>")
        i += 1
    return "<ul>" + "".join(items) + "</ul>", i


def _line(l: str) -> str | None:
    """A heading or a paragraph; blank lines and HTML comments → nothing."""
    if m := HEADING.match(l):
        n = min(len(m.group(1)) + 2, 6)
        return f"<h{n}>{_inline(m.group(2))}</h{n}>"
    if l.strip() and not l.startswith("<!--"):
        return f"<p>{_inline(l)}</p>"
    return None
