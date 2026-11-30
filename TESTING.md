# Test Brieflet on your repo (about 20 minutes)

Thanks for testing! You ask your AI agent the same 3 questions without and with Brieflet's docs, compare what it
used, and fill in a short [tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml).

Any agent works: Claude Code, OpenAI Codex, Cursor, GitHub Copilot, and others. Brieflet writes `CLAUDE.md` (read
by Claude Code) and `AGENTS.md` (read by Codex, Cursor, Copilot and many others). Both point to the same brief.

One run per question is noisy, so your result is one data point, not a verdict. That's fine: many small data points
from different repos and different agents are exactly what's missing.

## What you need

- A git repo you know well, so you can tell whether answers (and the docs) are right.
- [Ollama](https://ollama.com) with the two default models, and Docker or pipx (see [Quick start](README.md#quick-start)).
- An AI coding agent. Claude Code and Codex print exact numbers per run (below). Others: see "Any other agent".

## 1. Write 3 questions (2 min)

Questions you'd really ask about this codebase, the kind that make the AI search around. For example:

- "Where is a new user created, and what happens after?"
- "Which services talk to the database directly?"
- "How does a request get from the API to the background jobs?"

Write them down. You'll ask the exact same text twice.

## 2. Ask them WITHOUT Brieflet (5 min)

In the repo folder, before you run Brieflet, ask each question as its own fresh run. Don't ask all of them in one
chat: the agent would remember the code from the earlier questions, and the numbers wouldn't be fair.

**Claude Code:**

```
claude -p "Where is a new user created, and what happens after?" --output-format json
```

Note `total_cost_usd` and `num_turns` from the JSON at the end. (`total_cost_usd` is the API price of the answer; on a
Claude subscription it shows the same number but you aren't billed it.)

**OpenAI Codex CLI:**

```
codex exec --json "Where is a new user created, and what happens after?"
```

It prints one JSON event per line. Note the `usage` numbers in the last `turn.completed` line (`input_tokens`,
`cached_input_tokens`, `output_tokens`).

**Any other agent (Cursor, Copilot, …):** start a new chat for each question. If your tool shows tokens or cost per
request (for example Cursor's usage page), note them. If it doesn't, note how many files it opened or searched and
roughly how long it took.

Also note whether each answer was right.

## 3. Run Brieflet (5–15 min)

From the repo folder, use the Docker or pipx command from the [Quick start](README.md#quick-start). Note:

- how long it took, and your machine (laptop/desktop, GPU or not),
- whether the new files look right: open `AI_CONTEXT.md` and `docs/architecture/components.md`.
  Anything wrong or missing? That's the most useful thing you can tell us.

Brieflet only creates `CLAUDE.md` and `AGENTS.md` if your repo doesn't have them. If it already had one, add this line
to it so your agent reads the brief: `Read AI_CONTEXT.md first, then LEARNED.md.`

## 4. Ask them again WITH Brieflet (5 min)

Same 3 questions, same command, same agent and model, fresh run each. Note the same numbers and whether each answer
was right.

## 5. Send the report (2 min)

Open a [tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml) and fill in
what you noted. Bad results are just as welcome as good ones.

Don't want to keep Brieflet's files afterwards? Delete `AI_CONTEXT.md`, `DECISIONS.md`, `LEARNED.md`,
`docs/architecture/components.md`, `docs/decisions/`, and `CLAUDE.md` / `AGENTS.md` if Brieflet created them.
`git status` shows which ones are new.

## How this relates to the published numbers

The numbers on the site and in the README come from the benchmark in [`bench/`](bench/). It does the same
with-and-without check, but more carefully: 10 questions per repo, reference answers written before the runs,
fresh sessions, read-only tools, and a judge model scoring every answer. So far it was measured with Claude only.
The questions, reference points and method ([`bench/SPEC.md`](bench/SPEC.md)) are public.
