# Brieflet: system overview

One page: what Brieflet is, how it is built, and how to run and test it. The code map with every file is in
[ARCHITECTURE.md](../ARCHITECTURE.md).

## Purpose

AI coding agents (Claude Code, Codex, Cursor, GitHub Copilot) spend most of their tokens reading code to find out
how a repo fits together. Brieflet writes that answer down once, as short Markdown files in the repo, so the agent
reads a page instead of digging through the code for every question.

- **Local-first.** The docs are written by a model on your own machine ([Ollama](https://ollama.com)). The code never
  leaves it and the run costs $0.
- **Structure from the code, not a model guess.** The component diagram and the decision candidates come from a scan
  of manifests, Compose files, Dockerfiles and .NET Aspire AppHosts. The model only adds names and prose.
- **Stays current.** `brieflet pr` rewrites the docs on a branch and commits only its own files, so the brief can be
  refreshed on every pull request.
- **Learns.** `LEARNED.md` collects one-line facts the agent had to dig out of the code. Every run keeps the ones that
  still point at real files.

What it writes into the repo: `AI_CONTEXT.md` (the brief), `docs/architecture/components.md` (Mermaid diagram),
`docs/decisions/` + `DECISIONS.md` (decision records), `HANDOVER.md` (run, CI, owners, decisions, risks for a team
taking over; plugins can add sections through the `brieflet.handover_sections` entry point), `LEARNED.md`, and `CLAUDE.md` / `AGENTS.md` pointers (only if
the repo has none).

## Components

What happens on `brieflet init` (and on every pull request with `brieflet pr`):

```mermaid
flowchart LR
  repo[(Your repo)] --> scan[1 Scan the code<br/>manifests, Compose,<br/>Dockerfiles, .NET Aspire]
  scan --> cost{2 Cost check<br/>local = $0}
  cost --> llm[3 Local model writes<br/>names, brief, records]
  llm --> check[4 Check answers<br/>drop wrong paths, secrets]
  check --> out[5 Brief files<br/>AI_CONTEXT.md, diagram,<br/>decisions, HANDOVER.md, LEARNED.md]
  out -->|committed, refreshed on every PR| repo
  agent([Any AI agent]) -->|reads first| out
```

How the code is layered (dependencies point down only):

```mermaid
flowchart TB
  P[Presentation<br/>CLI, Markdown views] --> A[Application<br/>use cases, cost check, answer checks]
  I[Infrastructure<br/>git, scanners, model gateway, files] --> A
  A --> D[Domain<br/>components, decisions, learned facts]
```

| Part | Job |
|---|---|
| CLI (`presentation/cli.py`) | Parses `init` / `pr`, prints the plan and cost, runs one use case, prints the result as JSON |
| GenerateBrief (`application/generate_brief.py`) | Scan → plan the model calls → ask the model → keep only answers it can verify → return a `Brief` (data) |
| UpdatePrDocs (`application/pr_docs.py`) | Runs `init` on a checked-out branch and commits only Brieflet's files, with a loop guard |
| Cost check (`application/cost_check.py`) | Local = $0; anything paid shows a worst-case estimate first and needs `--yes` |
| Scanners (`infrastructure/dotnet`, `infrastructure/generic`) | Build the component graph and decision candidates from the code. Aspire first, then any language |
| Model gateway (`infrastructure/llm`) | Two roles on one backend: a small model for labels, a bigger one for prose. Counts every call |
| Views (`presentation/views`) | The only place that knows what the generated Markdown looks like |
| Benchmark (`bench/`) | Separate app, same layers: runs questions with and without the docs and reports tokens, time, cost and quality |

**Layers.** Dependencies point inward only, as in the second diagram. The domain does no IO. A test (`tests/test_architecture.py`) fails the build if any file breaks this rule. Only `bootstrap.py` wires
concrete classes together.

**Extending.** Other model backends and benchmark readers plug in as separate Python packages through entry points
(`brieflet.llm_backends`, `brieflet.bench_runners`, `brieflet.bench_judges`). The core ships local models only and
never imports a cloud SDK.

## Run it

Needs: Python 3.10+, git, and [Ollama](https://ollama.com) running on the same machine (or Docker instead of Python).
The two default models are a few GB of downloads; 16 GB RAM recommended; a GPU makes it much faster.

1. Pull the two default models (one time):

```
ollama pull qwen3.5:9b
```

```
ollama pull hf.co/prism-ml/Bonsai-27B-gguf:Q1_0
```

2. Install Brieflet:

```
pipx install git+https://github.com/Georgesarkis/Brieflet
```

3. Go to the repo you want documented and see the plan first. It calls no model:

```
brieflet init . --plan
```

You should see the number of components, decision candidates and model calls, and `Cost: $0 (local model).`

4. Write the docs:

```
brieflet init .
```

It prints JSON with the files it wrote and any notes.
Optional better writer: run Ternary Bonsai 27B in a llama.cpp server on the same machine and Brieflet uses it
automatically ([README](../README.md#better-writer-optional-ternary-bonsai-27b)). Without a GPU, a big repo can take 10–40 minutes.
Low on RAM: `brieflet init . --small-model qwen3.5:9b --write-model qwen3.5:9b`.

5. Open `AI_CONTEXT.md` and `docs/architecture/components.md` and check they describe your repo. Commit them if you
want your agent to use them.

Docker instead of pipx (Linux shown; macOS and Windows commands in the [README](../README.md#quick-start)):

```
docker run --rm -v "$PWD:/repo" --user "$(id -u):$(id -g)" --add-host=host.docker.internal:host-gateway ghcr.io/georgesarkis/brieflet
```

Ollama on another machine: set `OLLAMA_URL=http://that-machine:11434`.

## Test it

**Unit tests** (offline, no model, no cost). They also run on every pull request:

```
git clone https://github.com/Georgesarkis/Brieflet
```

```
cd Brieflet && pip install -e . pytest
```

```
python -m pytest
```

**Does it help on your repo?** [TESTING.md](../TESTING.md) is a 20-minute check: ask your agent the same questions
with and without the brief and compare tokens and answers. Report results with the
[tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml).

**Benchmark.** `bench/` repeats that check at scale (several repos, 10 questions each, a judge scores every answer).
`python -m bench plan -c <config>` shows the matrix and cost and spends nothing. Method and fairness rules:
[bench/SPEC.md](../bench/SPEC.md).

## Limits today

- Measured with Claude only so far, on 3 open-source repos with 10 questions each: −32%, −16% and −4% tokens per good
  answer versus no docs. Small sample; on some repos and question types (runtime behaviour, debugging) there is no
  saving.
- The local model writes the prose and can get details wrong: read `AI_CONTEXT.md` once before committing it.
- The diagram keeps at most 15 boxes; big monorepos are grouped by folder.
