# Certo v0.2.6

Upgrade if you install Certo on a new machine: from early December 2026
a new install of 0.2.5 fails on every run with "No module named
'authlib'". This release fixes that, and adds:

- **Check that the app starts.** With `CERTO_APP_START`, Certo starts
  your web app or server after the tests, waits for an HTTP answer, and
  stops it. Opt-in.
- **`--auto-model` moves on from a slow model.** A model that uses up
  half of the time hands the task to the next one.
- **Docker execution works from an installed Certo**, and has now run
  against a real container.
- **Node:** ESLint and TypeScript checks run from the project's own
  configuration, without a script in `package.json`.
- **`certo models draft-profiles`** turns a sentence such as "cheap
  first, Sonnet only for debugging" into task profiles for you to
  review.
- **New models in Certo's list:** Qwen4 35B-A3B (local, via Ollama) and
  MiniMax M3.1 Flash, and fresh third-party scores and prices for every
  model.
- Smaller things: a settings file for one MCP server, an opt-in undo of
  a fix attempt that made things worse, a `best_of` benchmark strategy,
  better benchmark cost estimates, and a guide to installing and
  upgrading.

Not measured on the benchmark yet: the app start check, the hand-over
in `--auto-model`, the undo of a worse fix attempt, and `best_of`. Each
section below says so.

## New models: Qwen4 35B-A3B and MiniMax

Certo's own model list, the one every install reads, has two new
models. Enable one in your `models.yaml` by its name to let
`--auto-model` and `--escalate` use it:

| Name | Model | Notes |
|---|---|---|
| `qwen4-35b-local` | `ollama/qwen4:35b-a3b-q4_K_M` | Alibaba's new open model (4 December). Clearly stronger than `qwen3.8:27b` on published agent benchmarks, with 3B active parameters. Needs about 40 GB of free memory. In Certo's benchmark it passed the hidden tests on 10 of 13 tasks, against 8 for `qwen3.8:27b` ([record](../benchmark/qwen4-vs-qwen38-0.2.6.md)). |
| `minimax-m3.1-flash` | `minimax/MiniMax-M3.1-Flash` | Cheap and fast, $0.15 / $0.60, but it often answers confidently when it doesn't know: rated low on precision. |

`certo init` now suggests `qwen4:35b-a3b-q4_K_M` for Ollama, then `qwen3.8:27b` for machines with less memory; it still picks whichever of them you have installed.

MiniMax needs `MINIMAX_API_KEY`, and `certo init` now offers MiniMax
as a provider, with M3.1 Flash as its default. MiniMax M4, its new flagship, joins
the list once LiteLLM can price it, so that its runs show a cost and a
cost limit can stop them. The third-party scores and prices
behind `certo models refresh` were updated on 5 December too. See
[Certo's own list](../reference/models-yaml.md#certos-own-list-and-profiles).

Three ratings in the list moved up with the new data: GPT-6.1 Terra
reasoning 3 → 4 (so `--auto-model` can now start debugging tasks on
Terra, which costs less than Sol), DeepSeek V4 Pro code 2 → 3, and
Kimi K3 code 3 → 4.

## New: check that the app starts (opt-in)

Tests can pass on an app that doesn't start. Set `CERTO_APP_START` to
the command that starts your web app or server, and after the project's
own checks Certo starts it on a free port (given in the `PORT`
environment variable), waits for an HTTP answer at `CERTO_APP_URL`, and
stops it. An app that ends, doesn't answer in `CERTO_APP_READY_SECONDS`,
or answers only with errors is a failed check, and the agent gets a fix
attempt with the app's output. During a run the agent is told the
command and the port rule. `certo verify` runs the check too. HTTP
only, not under Docker, and not measured yet. See
[Check that the app starts](../guides/check-that-the-app-starts.md).

## Fixed: a new install failed with "No module named 'authlib'"

From early December 2026, a new install of Certo ended every command
but `--version` and `--help` with `ModuleNotFoundError: No module named
'authlib'`: a library Certo is built on needs it, and it was no longer
installed along with another one. Certo now lists it among its own
dependencies. Installs made earlier were not affected. For an older
version, see
[Troubleshooting](../troubleshooting.md#no-module-named-authlib-on-every-command).

## Changed: `--auto-model` moves on when a model is too slow

With `--auto-model`, a model that has another one after it now gets half
of the time left when it starts, as a rung of `--escalate` does. When it
uses that up without finishing, the next model goes on in the same
conversation, from the files and steps the first one left. Before, a
slow model could use the whole time budget and the run ended
`budget_exhausted` with no other model tried: in a benchmark run a local
model did that on a task a cloud model finished in 8 minutes
([record](../benchmark/auto-fit-vs-weights-0.2.6.md)). The last model in
the order still gets all the time that is left. Tested, but not yet
seen in a live run. Not under `--execution
docker`, where Certo can't switch models during a run. See
[Auto-model or escalation](../concepts/auto-model-or-escalation.md).

## New: a benchmark strategy with several attempts

`strategy: best_of` in a benchmark file gives one model up to five
attempts at each task, each from the task's starting files; the first
attempt Certo says is `verified` is kept. Next to a `single` arm of the
same model it shows what more attempts solve and what they cost. Not
measured yet. See
[`strategy: best_of`](../reference/bench-yaml.md#strategy-best_of).

## New: ESLint and TypeScript checks without a script

For a Node project, Certo ran lint and type checks only when
`package.json` had a script for them. Now a project that configures
ESLint (`eslint.config.js`, `.eslintrc.*`) or TypeScript
(`tsconfig.json`) and has the tool installed gets `eslint .` or
`tsc --noEmit` as an extra check, as a Python project that configures
ruff does. The project's own script still wins, and Certo never
installs the tool: configured but not installed is `unavailable`, not
`failed`. See
[Node in detail](../reference/verification-by-language.md#node-in-detail).

## Docs: installing, upgrading and removing Certo

A new guide gathers what was spread over several pages: install with uv
or pip (Windows too), the optional parts and what each is for,
upgrading, and removing Certo and its settings:
[Install, upgrade and remove Certo](../guides/install-and-upgrade.md).

## Changed: benchmark cost estimates from earlier results

The plan `certo bench` prints prices a model with no measured runs on
this computer from the earlier results next to the new ones (each
folder's `cost.json`), before falling back to the fixed guess of 500k
input tokens a run. See
[the cost estimate](../guides/benchmark.md#run-it).

## New: a model drafts your task profiles

`certo models draft-profiles "cheap first, Sonnet only for debugging"`
turns a description in plain words into task profiles for
`--auto-model`. One model call, never during a run; Certo checks the
draft (only models you enabled, only known ratings) and writes it to
`task_profiles.draft.yaml`, which no run reads until you rename it. See
[Let a model draft the profiles](../guides/pick-models-automatically.md#let-a-model-draft-the-profiles).

## New: undo a fix attempt that made things worse (opt-in)

With `CERTO_UNDO_WORSE_FIX=yes`, when a fix attempt leaves more checks
failing than before it, Certo puts the files back as they were before
the attempt, runs the checks again and tells the agent to try another
way. The undone files stay in a checkpoint. Off by default, and not
measured on the benchmark yet. See
[Undo a fix attempt that made things worse](../guides/checkpoints.md#undo-a-fix-attempt-that-made-things-worse).

## Fixed: Docker execution from an installed Certo

`--execution docker` builds its image on first use, and until now that
build only worked from a checkout of the repository. The Dockerfile now
ships in the package, so the build also works after `pip install` or
`uv tool install`. Tried against a real container for the first time
([the record](../benchmark/docker-run-0.2.6.md)), which found two more
things, both fixed: the agent server left `conversations/` and
`bash_events/` folders in the project, and its log filled the output
(it now shows only with `--verbose`). Remove an older image so it is
built again: `docker rmi certo/agent-server:local`. The guide now also
covers installing Docker and what a first run looks like:
[Run in Docker](../guides/run-in-docker.md).

## New: a settings file for the MCP server

`certo mcp --settings FILE` gives one MCP server its own settings file,
read in place of the user settings file: its own model, time budget and
limits, while your other Certo commands keep theirs. The file has the
same format as `~/.config/certo/.env`, and a key can stay out of it
with a `${NAME}` reference. Your model files are still found in the
user settings folder. See
[One server with its own settings](../guides/use-certo-over-mcp.md#one-server-with-its-own-settings).
