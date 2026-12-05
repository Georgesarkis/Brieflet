# Brieflet

**Short AI context for your repo, written by a local model. Your AI assistant reads less and answers for less.**

Website: https://georgesarkis.github.io/Brieflet/

Brieflet reads a repository and writes a short brief: what the parts are, how they talk, where to look, and why
things are built the way they are. Your AI agent (Claude Code, Codex, Cursor, GitHub Copilot, …) reads the brief first,
instead of digging through the code for every question.

- **Local-first.** A model on your own machine ([Ollama](https://ollama.com)) writes the brief. Free, and your code
  never leaves it.
- **Any language.** The component diagram comes from the code (manifests, Compose, Dockerfiles, .NET Aspire), not
  from a model guess.
- **Measured.** A public benchmark scores every answer for quality and counts tokens and cost per good answer.

## Results so far

Tokens per good answer versus no docs. Claude Sonnet answered 10 real questions per repo with each setup, and an
Opus judge scored every answer against reference points written before the runs. Lower is better.

| Repo | Type | Brieflet vs no docs |
|---|---|---|
| [dotnet/eShop](https://github.com/dotnet/eShop) | .NET microservices | **−32%** |
| [eShopOnWeb](https://github.com/dotnet-architecture/eShopOnWeb) | .NET monolith | **−16%** |
| [cal.com](https://github.com/calcom/cal.com) | TypeScript monorepo, ~120 packages | **−4%** |
| **Average** | | **−17%** |

On cal.com, the repo's own hand-written AI docs (CLAUDE.md, AGENTS.md, …) cost **+54%** tokens per good answer and
CodeGraph (a code graph tool) **+50%**, for about the same quality.

Early and small: 3 repos, 10 questions each, mostly one run per question, measured with Claude only so far
(other agents read the same files but are untested: that's what [testers](TESTING.md) help with). The method is in
[`bench/SPEC.md`](bench/SPEC.md). **Want to help test?** [TESTING.md](TESTING.md) is a 20-minute with/without check on your own repo, and
the [tester report](https://github.com/Georgesarkis/Brieflet/issues/new?template=tester-report.yml) is where results go, good or bad.

## Quick start

You need [Ollama](https://ollama.com) running with the two default models (one time, ~11 GB):

```
ollama pull qwen3.5:9b
```

```
ollama pull hf.co/prism-ml/Bonsai-27B-gguf:Q1_0
```

Then run Brieflet from inside the repo you want documented. Pick **one** way.

**Docker** (nothing else to install). Start Docker first (on Windows and macOS: open Docker Desktop and wait
until it says it's running). Then `cd` into the repo you want documented and run the command for your system.
The current folder is mounted into the container at `/repo`; Brieflet writes its files there, so they land in your repo.

Linux:

```
docker run --rm -v "$PWD:/repo" --user "$(id -u):$(id -g)" --add-host=host.docker.internal:host-gateway ghcr.io/georgesarkis/brieflet
```

macOS (Terminal, zsh or bash):

```
docker run --rm -v "$PWD:/repo" ghcr.io/georgesarkis/brieflet
```

Windows (PowerShell):

```
docker run --rm -v "${PWD}:/repo" ghcr.io/georgesarkis/brieflet
```

Windows (cmd):

```
docker run --rm -v "%cd%:/repo" ghcr.io/georgesarkis/brieflet
```

The container reaches Ollama on your machine at `host.docker.internal:11434`. Docker Desktop (Windows, macOS)
provides that name; on Linux the `--add-host` flag does. `--user` is only needed on Linux, so the new files belong
to you instead of root; Docker Desktop already maps them to your user.

<details>
<summary>Docker troubleshooting</summary>

- `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified` (Windows) or
  `Cannot connect to the Docker daemon` (macOS/Linux): Docker isn't running. Start Docker Desktop (Linux:
  `sudo systemctl start docker`), wait until it's ready, then run the command again.
- `$PWD:/repo` fails in PowerShell: use `${PWD}` (with braces), as above. In cmd use `%cd%`.
- Can't reach Ollama on Linux: Ollama listens on `127.0.0.1` by default, which the container can't see. Set
  `OLLAMA_HOST=0.0.0.0` for the Ollama service, or add `--network host -e OLLAMA_URL=http://localhost:11434`.
- Repo in OneDrive/iCloud: make the folder "always keep on this device" first; cloud-only files can't be read.

</details>

**pipx** (a `brieflet` command on your PATH, Python 3.10+):

```
pipx install git+https://github.com/Georgesarkis/Brieflet
```

```
brieflet init
```

**From source:**

```
git clone https://github.com/Georgesarkis/Brieflet && cd Brieflet && pip install .
```

```
brieflet init path/to/repo
```

Commit the new files and your assistant reads them from now on.

## What it writes

| File | What's in it |
|---|---|
| `AI_CONTEXT.md` | The brief: parts, how they talk, where to look |
| `docs/architecture/components.md` | Component diagram (Mermaid), built from the code |
| `docs/decisions/` + `DECISIONS.md` | Short decision records (framework, database, messaging, CI, …) |
| `HANDOVER.md` | For a team taking over: toolchain, run commands, CI workflows and the secret names they need, code owners, decisions, licenses, risks, what to ask the outgoing team, first week (`--no-handover` skips it) |
| `LEARNED.md` | Facts your assistant adds while it works (see below) |
| `CLAUDE.md` | A pointer to the files above, so Claude Code reads them first |
| `AGENTS.md` | The same pointer for Codex, Cursor, GitHub Copilot and other agents that read `AGENTS.md` |

`CLAUDE.md` and `AGENTS.md` are only written if your repo doesn't have them yet; your own are never overwritten.
If you have one, add a line like `Read AI_CONTEXT.md first, then LEARNED.md.` to it.

Each generated doc ends with one line, *Generated by Brieflet*. Keep it if Brieflet helps you; `--no-footer`
(or `BRIEFLET_FOOTER=0`) leaves it out.

## Options

```
brieflet init [repo] --plan        # show what it will do, calls no model
brieflet init [repo]               # write the docs (repo = current folder if left out)
brieflet init [repo] --out DIR     # write somewhere else
brieflet init --small-model qwen3.5:9b --write-model qwen3.5:9b   # other Ollama models
```

With Docker, add the same arguments after the image name, e.g. `... ghcr.io/georgesarkis/brieflet init --plan`.
Ollama on another machine: set `OLLAMA_URL` (Docker: `-e OLLAMA_URL=http://my-gpu-box:11434`).

Other model backends plug in through the `brieflet.llm_backends` entry point group (see
[ARCHITECTURE.md](ARCHITECTURE.md)). A paid backend prints a cost estimate first and needs `--yes`.

## Better writer (optional): Ternary Bonsai 27B

Brieflet uses **Ternary Bonsai 27B** (PrismML's newer Bonsai) to write the docs when your machine serves it, and the
1-bit Bonsai from Ollama otherwise. `brieflet init --plan` shows which one it picked (`write=…`). Ollama can't run Ternary Bonsai yet, so it
runs in a llama.cpp server on the same machine (~7.6 GB download, about 10 GB of GPU or unified memory):

1. Install llama.cpp (`brew install llama.cpp` on macOS/Linux, `winget install llama.cpp` on Windows, or a release from
   [github.com/ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp/releases)).
2. Download `Ternary-Bonsai-27B-Q2_g64.gguf` from
   [prism-ml/Ternary-Bonsai-27B-gguf](https://huggingface.co/prism-ml/Ternary-Bonsai-27B-gguf) (the file for standard
   llama.cpp; PrismML's own llama.cpp build uses the faster `PQ2_0` file).
3. Start it and leave it running:

```
llama-server -m Ternary-Bonsai-27B-Q2_g64.gguf --port 8080 -c 16384 -ngl 99
```

Brieflet finds it on `http://127.0.0.1:8080` (other port: set `LLAMACPP_URL`). The server must run on the same
machine; Docker reaches it through `host.docker.internal`. Labels still come from `qwen3.5:9b` in Ollama.

## How it works

**The diagram comes from the code:**

- **.NET Aspire**: the AppHost (resources, references, endpoints) plus each project's HTTP/gRPC clients.
- **Everything else**: package manifests (`package.json`, `pyproject.toml`, `setup.py`, `requirements.txt`, `go.mod`,
  `Cargo.toml`, `pom.xml`, `build.gradle`, `*.csproj`, `composer.json`, `Gemfile`), Docker Compose services,
  Dockerfiles, entry points and the dependencies between projects. Known images and client libraries (Postgres,
  Redis, Kafka, RabbitMQ, …) become infrastructure boxes. A repo with no manifests gets one box per top code folder.
- **Git submodules** are read too, at the commit the repo pins (check them out first: `git submodule update --init
  --recursive`; one that isn't checked out is reported in the output).
- **Big monorepos** (100+ packages): the diagram keeps 15 boxes. Apps and the biggest and most used libraries stay;
  the rest become one group box per folder (`packages/*`). Examples, tests, docs, `node_modules` and dev-tool
  containers nobody calls are left out.

**Decision records** come from what the code shows: Compose, Kubernetes, Terraform, CI, monorepo tools, gRPC/GraphQL
schemas, and dependencies (web framework, database + ORM, message bus, auth, background jobs).

**The local model** writes the labels and the prose on top of what the scan found. The structure is not a model guess,
but the prose can still get things wrong: read `AI_CONTEXT.md` once before you commit it.

**Self-improving notes (`LEARNED.md`).** The rule in `CLAUDE.md` / `AGENTS.md` tells the assistant: if the docs didn't answer and you
had to search the code, add one line `- <fact> → \`path\`` to `LEARNED.md`, so the next question doesn't dig the same
code again. Every `brieflet init` keeps those lines and drops ones whose file is gone, duplicates and secret-looking
text (max 60 lines). Honest status: the benchmark hasn't shown a clear gain from this yet (cal.com: −7% with it vs
−4% without, within noise at 10 questions).

## Keep the brief up to date

`brieflet pr` on a checked-out branch writes the brief and adds one commit, `docs: update AI context [brieflet]`,
with only Brieflet's own files (`CLAUDE.md` and `AGENTS.md` only if you have none). `--push-to BRANCH` pushes it. If the last commit
is already Brieflet's, it does nothing. Run it before you open a pull request, or from your own CI.

## Benchmark

The numbers above come from [`bench/`](bench/). It runs each question with each setup ("arm": no docs, Brieflet,
a rival tool, the repo's own docs), scores answers with a judge, and reports tokens, time and cost per good answer
(judge score 2–3).

```
cp bench/bench.example.yaml bench/bench.yaml
```

```
python -m bench plan -c bench/bench.yaml
```

`plan` shows the run matrix and a cost estimate and spends nothing. Then `learn` (only for arms with
`learn: true`), `run`, `judge`, `report` and `dashboard` with the same `-c`.

- Built-in runner: `fake` (offline, checks the pipeline). Reader models and the judge are plugins
  (`brieflet.bench_runners`, `brieflet.bench_judges` entry point groups). Paid ones need a price, `--yes` and
  `max_usd`.
- Learning is measured fairly: questions are split in folds. The arm learns on one fold and is scored on the other,
  so it never sees facts from the question it is scored on.
- Shipped question sets (10 questions each, reference points in `*.refs.yaml`): `bench/pilot.yaml` (eShop),
  `bench/eshoponweb.yaml` (eShopOnWeb), `bench/calcom.yaml` (cal.com, each question has a same-area twin in the other
  fold).
- `python -m bench dashboard` builds `results/index.html`: pick one or more tested repos and compare setups.

Spec and fairness rules: [`bench/SPEC.md`](bench/SPEC.md).

## Code layout

Clean Architecture: `domain` → `application` → `infrastructure` / `presentation`, the same in the engine and the
benchmark, checked by a test. One-page overview with a component diagram: [docs/SYSTEM.md](docs/SYSTEM.md).
Map and where new code goes: [ARCHITECTURE.md](ARCHITECTURE.md).

Tests: `pip install pytest` then `python -m pytest`.

## Used by

Using Brieflet in your team or company? Open a pull request that adds a line here, or an issue with your name and
logo link. Opt-in only, never collected automatically.

- *(your project here)*

## Support

Brieflet is free and local-first. If it saves you tokens, [sponsor the project](https://github.com/sponsors/Georgesarkis)
to help cover model and benchmark costs.

Sponsors (updated automatically every day):

**Team ($50/month)**

<!-- sponsors-team --><!-- sponsors-team -->

**Supporters ($10/month)**

<!-- sponsors-supporters --><!-- sponsors-supporters -->

## Contributing

Pull requests welcome. See [CONTRIBUTING.md](CONTRIBUTING.md); first-time contributors sign the [CLA](CLA.md)
with one comment in the pull request.

## License

[Apache License 2.0](LICENSE). Copyright 2026 George Sarkis. Free to use, change and ship, including in commercial
work; keep the [NOTICE](NOTICE) file when you redistribute.
