"""View: AGENTS.md, the same short pointer for Codex, Cursor, Copilot and other agents that read AGENTS.md."""
from __future__ import annotations

from . import claude_md

FILE = "AGENTS.md"

TEXT = claude_md.TEXT.replace("# CLAUDE.md", "# AGENTS.md", 1)
