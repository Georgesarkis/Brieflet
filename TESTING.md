# Test Brieflet on your repo (about 20 minutes)

Thanks for testing! You'll run the same 3 questions with and without Brieflet's docs and compare what your AI
assistant used. Then you fill in a short [tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml).

One run per question is noisy, so your result is one data point, not a verdict. That's fine: many small data points
from different repos are exactly what's missing.

## What you need

- A git repo you know well, so you can tell whether answers (and the docs) are right.
- [Ollama](https://ollama.com) with the two default models, and Docker or pipx (see [Quick start](README.md#quick-start)).
- An AI coding assistant. The token check below uses [Claude Code](https://docs.claude.com/en/docs/claude-code),
  which prints exact numbers. Other tools work too if they show token use or cost per answer.

## 1. Write 3 questions (2 min)

Questions you'd really ask about this codebase, the kind that make the AI search around. For example:

- "Where is a new user created, and what happens after?"
- "Which services talk to the database directly?"
- "How does a request get from the API to the background jobs?"

Write them down. You'll ask the exact same text twice.

## 2. Ask them WITHOUT Brieflet (5 min)

In the repo folder, before you run Brieflet, ask each question as its own run:

```
claude -p "Where is a new user created, and what happens after?" --output-format json
```

The JSON at the end has `usage` (input, cache and output tokens), `num_turns` and `total_cost_usd`. Note
`total_cost_usd` and `num_turns` for each question. (`total_cost_usd` is the API price of the answer; on a Claude
subscription it shows the same number but you aren't billed it.)

Also note whether the answer was right.

## 3. Run Brieflet (5–15 min)

From the repo folder, use the Docker or pipx command from the [Quick start](README.md#quick-start). Note:

- how long it took, and your machine (laptop/desktop, GPU or not),
- whether the new files look right: open `AI_CONTEXT.md` and `docs/architecture/components.md`.
  Anything wrong or missing? That's the most useful thing you can tell us.

If your repo already had a `CLAUDE.md`, Brieflet leaves it alone. Add this line to it so Claude reads the brief:
`Read AI_CONTEXT.md first, then LEARNED.md.`

## 4. Ask them again WITH Brieflet (5 min)

Same 3 questions, same command, same model. Note `total_cost_usd`, `num_turns` and whether each answer was right.

## 5. Send the report (2 min)

Open a [tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml) and fill in
what you noted. Bad results are just as welcome as good ones.

Don't want to keep Brieflet's files afterwards? Delete `AI_CONTEXT.md`, `DECISIONS.md`, `LEARNED.md`,
`docs/architecture/components.md`, `docs/decisions/`, and `CLAUDE.md` if Brieflet created it. `git status` shows
which ones are new.

## How this relates to the published numbers

The numbers on the site and in the README come from the benchmark in [`bench/`](bench/). It does the same
with-and-without check, but more carefully: 10 questions per repo, reference answers written before the runs,
fresh sessions, read-only tools, and a judge model scoring every answer. The questions, reference points and method
([`bench/SPEC.md`](bench/SPEC.md)) are public.
