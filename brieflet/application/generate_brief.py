"""Use case: generate a repo's brief (labels, AI_CONTEXT, decision records, LEARNED.md) from code + a model.

Returns a Brief (data). Turning it into Markdown is the presentation layer's job; writing files is infrastructure's.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..domain import learned
from ..domain.components import ComponentGraph
from ..domain.decisions import MAX_RECORDS, DecisionCandidate, DecisionRecord
from ..domain.learned import LearnedFact
from . import prompts as P
from .model_answers import ContextDraft, context_from, decision_from, labels_from
from .ports import SMALL, WRITE, ComponentScanner, DecisionScanner, Folder, LanguageModel, ModelError, RepoSnapshot


class NoComponentsFound(Exception):
    """The repo has nothing Brieflet can draw: no AppHost, no package manifests, no compose file, no code folders."""


@dataclass
class BriefPlan:
    graph: ComponentGraph
    candidates: list[DecisionCandidate]
    calls: list[tuple[str, int, int]]          # (role, prompt chars, max output tokens), for the cost estimate


@dataclass
class Brief:
    graph: ComponentGraph
    labels: dict[str, str]
    context: ContextDraft
    decisions: list[DecisionRecord]
    learned: list[LearnedFact]
    write_claude_md: bool
    write_agents_md: bool         # same pointer for Codex, Cursor, Copilot (only if the repo has none)
    notes: list[str]


class GenerateBrief:
    def __init__(self, snapshot: RepoSnapshot, components: ComponentScanner, decisions: DecisionScanner,
                 model: LanguageModel, repo: Folder, writes_into_repo: bool, log: Callable[[str], None] = print):
        self.snapshot, self.components, self.decisions = snapshot, components, decisions
        self.model, self.repo, self.writes_into_repo, self.log = model, repo, writes_into_repo, log
        self.notes: list[str] = []
        self.calls_ok = self.calls_failed = 0

    def plan(self) -> BriefPlan:
        """What would run, without calling a model."""
        graph = self.components.scan(self.snapshot)
        graph.notes[:0] = [n for n in getattr(self.snapshot, "notes", []) if n not in graph.notes]  # e.g. skipped submodule
        if graph.is_empty:
            raise NoComponentsFound("No components found: no .NET Aspire AppHost, package manifests, compose file or code folders.")
        cands = self.decisions.scan(self.snapshot, graph)[:MAX_RECORDS]
        calls = [(SMALL, len(P.label_prompt(graph)) + len(P.LABEL_SYSTEM), P.MAX_OUT["labels"]),
                 (WRITE, len(P.context_prompt(graph, {}, self.snapshot.files)) + len(P.CONTEXT_SYSTEM), P.MAX_OUT["context"])]
        calls += [(WRITE, len(P.decision_prompt(c)) + len(P.DECISION_SYSTEM), P.MAX_OUT["decision"]) for c in cands]
        return BriefPlan(graph, cands, calls)

    def run(self, plan: BriefPlan) -> Brief:
        graph = plan.graph
        self.log(f"labels ({self.model.small}) …")
        labels = labels_from(self._ask(SMALL, P.LABEL_SYSTEM, P.label_prompt(graph), P.MAX_OUT["labels"]), graph)
        self.log(f"AI_CONTEXT ({self.model.write}) …")
        answer = self._ask(WRITE, P.CONTEXT_SYSTEM, P.context_prompt(graph, labels, self.snapshot.files), P.MAX_OUT["context"])
        context = context_from(answer, self._path_in_repo, self.notes)
        self._stop_if_model_never_answered()
        self.log(f"{len(plan.candidates)} decision records ({self.model.write}) …")
        records = self._decision_records(plan.candidates)
        facts = self._learned_facts()
        write_claude = not self.writes_into_repo or not self.repo.exists("CLAUDE.md")
        write_agents = not self.writes_into_repo or not self.repo.exists("AGENTS.md")
        return Brief(graph, labels, context, records, facts, write_claude, write_agents, [*graph.notes, *self.notes])

    # ---------------------------------------------------------------- steps
    def _ask(self, role: str, system: str, prompt: str, max_out: int) -> dict | None:
        try:
            answer = self.model.ask_json(role, system, prompt, max_out)[0]
        except ModelError as e:
            self.calls_failed += 1
            self.notes.append(f"model call failed ({role}): {e}")
            return None
        self.calls_ok += 1
        return answer

    def _stop_if_model_never_answered(self) -> None:
        """Labels + AI_CONTEXT both failed (backend not found, not logged in, server down): writing docs from no model
        output would look like success. Stop loudly instead, before any file is written."""
        if self.calls_failed and not self.calls_ok:
            first = next((n for n in self.notes if n.startswith("model call failed")), "")
            raise ModelError(f"every model call failed, no docs written. {first}")

    def _path_in_repo(self, p: str) -> bool:
        return self.snapshot.has(p) or self.snapshot.has_dir(p)

    def _decision_records(self, cands: list[DecisionCandidate]) -> list[DecisionRecord]:
        out: list[DecisionRecord] = []
        for c in cands:
            answer = self._ask(WRITE, P.DECISION_SYSTEM, P.decision_prompt(c), P.MAX_OUT["decision"])
            rec, problem = decision_from(answer, c, f"{len(out) + 1:04d}")
            if problem:
                self.notes.append(problem)
                continue
            out.append(rec)
        return out

    def _learned_facts(self) -> list[LearnedFact]:
        """Keep what assistants added to LEARNED.md, drop lines whose files are gone."""
        old = learned.parse_facts(self.repo.read(learned.FILE) or "")
        kept, dropped = learned.prune(old, lambda p: self.repo.exists(p.split(":")[0].split("#")[0]))
        self.notes += [f"LEARNED.md dropped: {d}" for d in dropped]
        return kept
